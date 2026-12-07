// Skyrim Cardio Hub: SKSE plugin entry point.
// SPDX-License-Identifier: GPL-3.0-or-later

#include "PCH.h"

#include "Config.h"
#include "Movement.h"
#include "UdpListener.h"

namespace
{
	constexpr auto kConfigPath = "Data/SKSE/Plugins/CardioHub.toml";

	void SetupLog()
	{
		auto dir = SKSE::log::log_directory();
		if (!dir) {
			return;
		}
		auto path = *dir / "CardioHub.log";
		auto sink = std::make_shared<spdlog::sinks::basic_file_sink_mt>(path.string(), true);
		auto logger = std::make_shared<spdlog::logger>("CardioHub", std::move(sink));
		logger->set_level(spdlog::level::info);
		logger->flush_on(spdlog::level::info);
		logger->set_pattern("[%Y-%m-%d %H:%M:%S.%e] [%l] %v");
		spdlog::set_default_logger(std::move(logger));
	}

	void OnMessage(SKSE::MessagingInterface::Message* a_msg)
	{
		using Msg = SKSE::MessagingInterface;
		switch (a_msg->type) {
		case Msg::kDataLoaded:
			if (CardioHub::UdpListener::Get().Start(CardioHub::Config::Get().listenPort)) {
				CardioHub::Movement::Get().StartTicker();
			}
			break;
		case Msg::kSaveGame:
			CardioHub::Movement::Get().OnSaveGame();
			break;
		case Msg::kPreLoadGame:
		case Msg::kPostLoadGame:
		case Msg::kNewGame:
			CardioHub::Movement::Get().OnGameLoaded();
			break;
		default:
			break;
		}
	}
}

SKSEPluginLoad(const SKSE::LoadInterface* a_skse)
{
	SKSE::Init(a_skse);
	SetupLog();

	const auto* plugin = SKSE::PluginDeclaration::GetSingleton();
	spdlog::info("{} v{} loaded", plugin->GetName(), plugin->GetVersion().string("."));

	CardioHub::Config::Load(kConfigPath);

	if (auto* messaging = SKSE::GetMessagingInterface()) {
		messaging->RegisterListener(OnMessage);
	}
	return true;
}
