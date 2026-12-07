// SPDX-License-Identifier: GPL-3.0-or-later
#include "UdpListener.h"

// WIN32_LEAN_AND_MEAN and NOMINMAX are set for the whole target in CMakeLists.txt.
#include <winsock2.h>
#include <ws2tcpip.h>

#include <nlohmann/json.hpp>

namespace CardioHub
{
	namespace
	{
		constexpr int kRecvTimeoutMs = 200;  // lets the thread notice stop requests
		constexpr std::size_t kMaxPacket = 2048;
		// A sequence number going backwards after this long means the hub restarted.
		constexpr auto kSeqResetAfter = std::chrono::seconds(1);
	}

	UdpListener& UdpListener::Get()
	{
		static UdpListener instance;
		return instance;
	}

	bool UdpListener::Start(std::uint16_t a_port)
	{
		WSADATA wsa{};
		if (const int err = WSAStartup(MAKEWORD(2, 2), &wsa); err != 0) {
			spdlog::error("WSAStartup failed: {}", err);
			return false;
		}

		const SOCKET sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
		if (sock == INVALID_SOCKET) {
			spdlog::error("socket() failed: {}", WSAGetLastError());
			return false;
		}

		DWORD timeout = kRecvTimeoutMs;
		setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char*>(&timeout), sizeof(timeout));

		sockaddr_in addr{};
		addr.sin_family = AF_INET;
		addr.sin_port = htons(a_port);
		addr.sin_addr.s_addr = htonl(INADDR_ANY);  // split mode: hub is on another machine
		if (bind(sock, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) == SOCKET_ERROR) {
			spdlog::error("bind() on UDP port {} failed: {} (port in use?)", a_port, WSAGetLastError());
			closesocket(sock);
			return false;
		}

		_thread = std::jthread([this, sock](std::stop_token st) { Run(st, static_cast<std::uintptr_t>(sock)); });
		spdlog::info("Listening for hub packets on UDP port {}", a_port);
		return true;
	}

	void UdpListener::Stop()
	{
		_thread.request_stop();
		if (_thread.joinable()) {
			_thread.join();
		}
	}

	void UdpListener::Run(std::stop_token a_stop, std::uintptr_t a_socket)
	{
		const auto sock = static_cast<SOCKET>(a_socket);
		char       buf[kMaxPacket];
		while (!a_stop.stop_requested()) {
			const int n = recv(sock, buf, sizeof(buf), 0);
			if (n > 0) {
				Handle(buf, static_cast<std::size_t>(n));
				continue;
			}
			const int err = WSAGetLastError();
			// Timeout is the normal idle case; WSAECONNRESET can follow an ICMP error. Both harmless.
			if (n == SOCKET_ERROR && err != WSAETIMEDOUT && err != WSAECONNRESET && err != WSAEMSGSIZE) {
				spdlog::warn("recv() failed: {}", err);
				std::this_thread::sleep_for(std::chrono::milliseconds(100));
			}
		}
		closesocket(sock);
		WSACleanup();
	}

	void UdpListener::Handle(const char* a_data, std::size_t a_size)
	{
		const auto now = Clock::now();
		const auto json = nlohmann::json::parse(a_data, a_data + a_size, nullptr, false);

		std::scoped_lock lock(_lock);
		++_stats.received;

		// Every field is type-checked before get<>(): an exception escaping this thread would
		// terminate the game, so a malformed packet must only ever be counted and dropped.
		const auto field = [&](const char* a_key) -> const nlohmann::json* {
			const auto it = json.find(a_key);
			return it == json.end() ? nullptr : &*it;
		};
		if (json.is_discarded() || !json.is_object()) {
			++_stats.invalid;
			return;
		}
		const auto* v = field("v");
		const auto* seq = field("seq");
		if (!v || !v->is_number_integer() || v->get<std::int64_t>() != 1 || !seq || !seq->is_number_integer()) {
			++_stats.invalid;
			return;
		}

		LivePacket p;
		p.seq = seq->get<std::int64_t>();
		p.received = now;
		if (const auto* mode = field("mode"); mode && mode->is_string()) {
			p.mode = mode->get<std::string>();
		}
		if (const auto* speed = field("speed_kmh"); speed && speed->is_number()) {
			const double kmh = speed->get<double>();
			p.speedKmh = std::isfinite(kmh) ? std::clamp(kmh, 0.0, 200.0) : 0.0;
		}
		if (const auto* paused = field("paused"); paused && paused->is_boolean()) {
			p.paused = paused->get<bool>();
		}

		if (_latest && p.seq <= _latest->seq && now - _latest->received < kSeqResetAfter) {
			++_stats.outOfOrder;
			return;
		}
		_latest = std::move(p);
		++_stats.accepted;
	}

	std::optional<LivePacket> UdpListener::Latest() const
	{
		std::scoped_lock lock(_lock);
		return _latest;
	}

	ListenerStats UdpListener::Stats() const
	{
		std::scoped_lock lock(_lock);
		return _stats;
	}
}
