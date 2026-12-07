// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <cstdint>
#include <filesystem>

namespace CardioHub
{
	struct Config
	{
		// [network]
		std::uint16_t listenPort = 47800;
		double        staleAfterS = 2.0;   // no packet for this long -> stop
		double        releaseAfterS = 10.0;  // no packet for this long -> give control back

		// [movement]
		bool   enabled = true;
		double worldScale = 1.0;          // real metres per in-game metre
		double kmhAtSpeedMult100 = 20.0;  // initial guess; Phase 1b measures the real value
		double unitsPerMeter = 70.0;      // 1 unit ~= 1.428 cm (verify in Phase 1b)
		double minSpeedMult = 0.0;
		double maxSpeedMult = 500.0;

		// [calibration]
		bool   csv = true;
		double csvHz = 5.0;

		static const Config& Get();
		static void          Load(const std::filesystem::path& a_path);
	};
}
