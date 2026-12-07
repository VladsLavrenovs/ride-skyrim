// SPDX-License-Identifier: GPL-3.0-or-later
#include "Movement.h"

#include "Config.h"

#include <cmath>

namespace CardioHub
{
	namespace
	{
		constexpr auto  kTickPeriod = std::chrono::milliseconds(50);  // 20 Hz
		constexpr auto  kMeasureWindow = std::chrono::milliseconds(1000);
		constexpr float kApplyEpsilon = 0.25f;     // don't touch SpeedMult for smaller changes
		constexpr float kTeleportUnits = 70.0f * 50.0f;  // > 50 m in one tick: teleport, reset window

		double Seconds(Clock::duration a_d)
		{
			return std::chrono::duration<double>(a_d).count();
		}

		float HorizontalDistance(const RE::NiPoint3& a, const RE::NiPoint3& b)
		{
			const float dx = a.x - b.x;
			const float dy = a.y - b.y;
			return std::sqrt(dx * dx + dy * dy);
		}

		// Movement speed is cached by the game; nudging CarryWeight forces it to recompute.
		void RefreshMovementSpeed(RE::Actor* a_player)
		{
			auto* avo = a_player->AsActorValueOwner();
			avo->ModActorValue(RE::ACTOR_VALUE_MODIFIER::kTemporary, RE::ActorValue::kCarryWeight, 0.1f);
			avo->ModActorValue(RE::ACTOR_VALUE_MODIFIER::kTemporary, RE::ActorValue::kCarryWeight, -0.1f);
		}
	}

	Movement& Movement::Get()
	{
		static Movement instance;
		return instance;
	}

	void Movement::StartTicker()
	{
		if (_ticker.joinable()) {
			return;
		}
		if (Config::Get().csv) {
			OpenCsv();
		}
		_ticker = std::jthread([this](std::stop_token st) {
			while (!st.stop_requested()) {
				std::this_thread::sleep_for(kTickPeriod);
				// Only one queued tick at a time, so loading screens don't pile up work.
				if (!_tickQueued.exchange(true)) {
					SKSE::GetTaskInterface()->AddTask([this] {
						Tick();
						_tickQueued = false;
					});
				}
			}
		});
	}

	void Movement::OnSaveGame()
	{
		auto* player = RE::PlayerCharacter::GetSingleton();
		if (_controlling && player) {
			ApplySpeedMult(player, _originalSpeedMult);
			_lastApplied = -1.0f;  // re-apply our value on the next tick
			spdlog::info("Save: restored SpeedMult {} for the save file", _originalSpeedMult);
		}
	}

	void Movement::OnGameLoaded()
	{
		_controlling = false;
		_lastApplied = -1.0f;
		_samples.clear();
	}

	void Movement::Tick()
	{
		auto* player = RE::PlayerCharacter::GetSingleton();
		auto* ui = RE::UI::GetSingleton();
		if (!player || !player->Is3DLoaded() || (ui && ui->GameIsPaused())) {
			_samples.clear();  // don't count paused time as standing still
			return;
		}

		const auto& cfg = Config::Get();
		const auto  now = Clock::now();
		const auto  pkt = UdpListener::Get().Latest();
		const auto  age = pkt ? Seconds(now - pkt->received) : 1e9;
		const bool  fresh = age < cfg.staleAfterS;
		const bool  hubActive = pkt && pkt->mode != "idle";

		const double measured = MeasureKmh(player->GetPosition(), now);
		double       targetKmh = 0.0;

		if (!cfg.enabled || !pkt || pkt->mode == "idle" || age >= cfg.releaseAfterS) {
			if (_controlling) {
				ReleaseControl(player, !pkt || pkt->mode == "idle" ? "hub idle" : "hub silent");
			}
		} else if (hubActive) {
			if (!_controlling) {
				TakeControl(player);
			}
			// Stale data -> target 0: the character stops instead of running on at the last speed.
			targetKmh = (fresh && !pkt->paused) ? pkt->speedKmh / cfg.worldScale : 0.0;
			const auto mult = static_cast<float>(std::clamp(
				targetKmh / cfg.kmhAtSpeedMult100 * 100.0, cfg.minSpeedMult, cfg.maxSpeedMult));
			if (_lastApplied < 0.0f || std::abs(mult - _lastApplied) > kApplyEpsilon) {
				ApplySpeedMult(player, mult);
				_lastApplied = mult;
			}
		}

		if (_csv.is_open() && (_controlling || hubActive)) {
			WriteCsv(player, pkt, fresh, targetKmh, measured, now);
		}

		if (_controlling && now - _lastStatsLog > std::chrono::seconds(10)) {
			_lastStatsLog = now;
			const auto s = UdpListener::Get().Stats();
			spdlog::info(
				"target={:.1f} km/h measured={:.1f} km/h SpeedMult={:.1f} | packets rx={} ok={} late={} bad={}",
				targetKmh, measured, _lastApplied, s.received, s.accepted, s.outOfOrder, s.invalid);
		}
	}

	void Movement::TakeControl(RE::Actor* a_player)
	{
		_originalSpeedMult = a_player->AsActorValueOwner()->GetBaseActorValue(RE::ActorValue::kSpeedMult);
		_controlling = true;
		_lastApplied = -1.0f;
		spdlog::info("Taking control of movement speed (original base SpeedMult {})", _originalSpeedMult);
	}

	void Movement::ReleaseControl(RE::Actor* a_player, const char* a_reason)
	{
		ApplySpeedMult(a_player, _originalSpeedMult);
		_controlling = false;
		_lastApplied = -1.0f;
		spdlog::info("Released movement speed ({}); SpeedMult back to {}", a_reason, _originalSpeedMult);
	}

	void Movement::ApplySpeedMult(RE::Actor* a_player, float a_value)
	{
		a_player->AsActorValueOwner()->SetBaseActorValue(RE::ActorValue::kSpeedMult, a_value);
		RefreshMovementSpeed(a_player);
	}

	double Movement::MeasureKmh(const RE::NiPoint3& a_pos, Clock::time_point a_now)
	{
		if (!_samples.empty() && HorizontalDistance(_samples.back().pos, a_pos) > kTeleportUnits) {
			_samples.clear();  // fast travel, coc, loading door
		}
		_samples.push_back({ a_now, a_pos });
		while (_samples.size() > 2 && a_now - _samples.front().t > kMeasureWindow) {
			_samples.pop_front();
		}
		if (_samples.size() < 2) {
			return _measuredKmh = 0.0;
		}
		const double dt = Seconds(_samples.back().t - _samples.front().t);
		if (dt < 0.2) {
			return _measuredKmh;
		}
		// Path length over the window (sum of segments), so curves aren't undercounted.
		double units = 0.0;
		for (std::size_t i = 1; i < _samples.size(); ++i) {
			units += HorizontalDistance(_samples[i - 1].pos, _samples[i].pos);
		}
		_measuredKmh = units / Config::Get().unitsPerMeter / dt * 3.6;
		return _measuredKmh;
	}

	void Movement::OpenCsv()
	{
		auto dir = SKSE::log::log_directory();
		if (!dir) {
			return;
		}
		const auto path = *dir / "CardioHub_calibration.csv";
		_csv.open(path, std::ios::out | std::ios::trunc);
		if (!_csv) {
			spdlog::warn("Could not open {}", path.string());
			return;
		}
		_csv << "t_s,seq,fresh,mode,target_kmh,speedmult_set,speedmult_actual,measured_kmh,"
				"running,sprinting,walking,pos_x,pos_y,pos_z\n";
		_csvStart = Clock::now();
		spdlog::info("Calibration CSV: {}", path.string());
	}

	void Movement::WriteCsv(RE::Actor* a_player, const std::optional<LivePacket>& a_pkt, bool a_fresh,
		double a_targetKmh, double a_measuredKmh, Clock::time_point a_now)
	{
		if (a_now < _csvNext) {
			return;
		}
		_csvNext = a_now + std::chrono::duration_cast<Clock::duration>(
							   std::chrono::duration<double>(1.0 / Config::Get().csvHz));

		const auto* state = a_player->AsActorState();
		const auto  pos = a_player->GetPosition();
		const float actual = a_player->AsActorValueOwner()->GetActorValue(RE::ActorValue::kSpeedMult);
		_csv << std::format("{:.2f},{},{},{},{:.2f},{:.2f},{:.2f},{:.2f},{},{},{},{:.1f},{:.1f},{:.1f}\n",
			Seconds(a_now - _csvStart), a_pkt ? a_pkt->seq : 0, a_fresh ? 1 : 0,
			a_pkt ? a_pkt->mode : "none", a_targetKmh, _lastApplied, actual, a_measuredKmh,
			state->IsRunning() ? 1 : 0, state->IsSprinting() ? 1 : 0, state->IsWalking() ? 1 : 0,
			pos.x, pos.y, pos.z);
		_csv.flush();
	}
}
