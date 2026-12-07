// SPDX-License-Identifier: GPL-3.0-or-later
#include "Config.h"

#include <algorithm>

#include <toml++/toml.hpp>

namespace CardioHub
{
	namespace
	{
		Config g_config;
	}

	const Config& Config::Get()
	{
		return g_config;
	}

	void Config::Load(const std::filesystem::path& a_path)
	{
		Config c;
		try {
			const auto tbl = toml::parse_file(a_path.string());

			const auto net = tbl["network"];
			c.listenPort = static_cast<std::uint16_t>(net["listen_port"].value_or<std::int64_t>(c.listenPort));
			c.staleAfterS = net["stale_after_s"].value_or(c.staleAfterS);
			c.releaseAfterS = net["release_after_s"].value_or(c.releaseAfterS);

			const auto mv = tbl["movement"];
			c.enabled = mv["enabled"].value_or(c.enabled);
			c.worldScale = mv["world_scale"].value_or(c.worldScale);
			c.kmhAtSpeedMult100 = mv["kmh_at_speedmult_100"].value_or(c.kmhAtSpeedMult100);
			c.unitsPerMeter = mv["units_per_meter"].value_or(c.unitsPerMeter);
			c.minSpeedMult = mv["min_speedmult"].value_or(c.minSpeedMult);
			c.maxSpeedMult = mv["max_speedmult"].value_or(c.maxSpeedMult);

			const auto cal = tbl["calibration"];
			c.csv = cal["csv"].value_or(c.csv);
			c.csvHz = cal["csv_hz"].value_or(c.csvHz);

			spdlog::info("Config loaded from {}", a_path.string());
		} catch (const toml::parse_error& e) {
			spdlog::warn("Config {}: {} (using defaults)", a_path.string(), e.what());
		}

		// Guard against values that would divide by zero or misbehave.
		if (c.worldScale <= 0.0) c.worldScale = 1.0;
		if (c.kmhAtSpeedMult100 <= 0.0) c.kmhAtSpeedMult100 = 20.0;
		if (c.unitsPerMeter <= 0.0) c.unitsPerMeter = 70.0;
		c.staleAfterS = std::max(0.2, c.staleAfterS);
		c.releaseAfterS = std::max(c.staleAfterS, c.releaseAfterS);
		c.csvHz = std::clamp(c.csvHz, 0.5, 20.0);
		c.maxSpeedMult = std::max(c.minSpeedMult, c.maxSpeedMult);

		spdlog::info(
			"port={} stale={}s release={}s world_scale={} kmh@100={} units/m={} speedmult=[{},{}] csv={}",
			c.listenPort, c.staleAfterS, c.releaseAfterS, c.worldScale, c.kmhAtSpeedMult100,
			c.unitsPerMeter, c.minSpeedMult, c.maxSpeedMult, c.csv);
		g_config = c;
	}
}
