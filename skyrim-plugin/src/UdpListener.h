// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>
#include <mutex>
#include <optional>
#include <string>
#include <thread>

namespace CardioHub
{
	using Clock = std::chrono::steady_clock;

	// Latest hub -> Skyrim live packet (protocol v1). Only the fields the plugin uses so far.
	struct LivePacket
	{
		std::int64_t      seq = 0;
		std::string       mode = "idle";  // "ride" | "walk" | "idle"
		double            speedKmh = 0.0;
		bool              paused = false;
		Clock::time_point received{};  // our own receive time; never trust the hub's clock
	};

	struct ListenerStats
	{
		std::uint64_t received = 0;
		std::uint64_t accepted = 0;
		std::uint64_t outOfOrder = 0;
		std::uint64_t invalid = 0;
	};

	// Receives live packets on a background thread; the game thread reads Latest().
	class UdpListener
	{
	public:
		static UdpListener& Get();

		bool Start(std::uint16_t a_port);
		void Stop();

		[[nodiscard]] std::optional<LivePacket> Latest() const;
		[[nodiscard]] ListenerStats             Stats() const;

	private:
		void Run(std::stop_token a_stop, std::uintptr_t a_socket);
		void Handle(const char* a_data, std::size_t a_size);

		mutable std::mutex        _lock;
		std::optional<LivePacket> _latest;
		ListenerStats             _stats;
		std::jthread              _thread;
	};
}
