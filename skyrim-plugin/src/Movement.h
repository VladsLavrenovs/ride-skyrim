// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "UdpListener.h"

#include <atomic>
#include <deque>
#include <fstream>
#include <thread>

namespace CardioHub
{
	// Drives the player's speed from hub packets and measures the speed actually achieved.
	// Tick() runs on the game's main thread (queued via the SKSE task interface).
	class Movement
	{
	public:
		static Movement& Get();

		void StartTicker();     // background thread that queues Tick() at ~20 Hz
		void OnSaveGame();      // restore original SpeedMult so it is never baked into a save
		void OnGameLoaded();    // new game / load: forget control state

	private:
		void Tick();
		void TakeControl(RE::Actor* a_player);
		void ReleaseControl(RE::Actor* a_player, const char* a_reason);
		void ApplySpeedMult(RE::Actor* a_player, float a_value);
		double MeasureKmh(const RE::NiPoint3& a_pos, Clock::time_point a_now);
		void WriteCsv(RE::Actor* a_player, const std::optional<LivePacket>& a_pkt, bool a_fresh,
			double a_targetKmh, double a_measuredKmh, Clock::time_point a_now);
		void OpenCsv();

		struct Sample
		{
			Clock::time_point t;
			RE::NiPoint3      pos;
		};

		std::jthread      _ticker;
		std::atomic<bool> _tickQueued{ false };

		bool  _controlling = false;
		float _originalSpeedMult = 100.0f;
		float _lastApplied = -1.0f;  // < 0: nothing applied yet / must re-apply

		std::deque<Sample> _samples;  // ~1 s window of positions for measured speed
		double             _measuredKmh = 0.0;

		std::ofstream     _csv;
		Clock::time_point _csvStart{};
		Clock::time_point _csvNext{};
		Clock::time_point _lastStatsLog{};
	};
}
