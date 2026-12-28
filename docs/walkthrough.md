# Loom walkthrough outline (about 7 minutes)

Before recording, plan a trip through bad weather so the routes differ. Check a national wind or snow forecast for a good corridor, and have the app and the code open.

| Time | Show | Say |
| --- | --- | --- |
| 0:00 | The form | Who it is for, and the three things it weighs: weather, load, time. |
| 0:30 | Submit the stormy trip | Three routes from a truck-specific engine. The routes appear first, then the heatmap. |
| 1:15 | The green sign and route cards | Read out the reason. Compare the risk strips: where the bad miles are, not just how many. |
| 2:00 | Checkpoint table, click a row | The ETA is local to the stop, and the weather is for that hour, not for now. |
| 2:45 | Play the 48-hour slider | The truck and the weather move together. Switch between Risk, Wind, Rain and Snow. |
| 3:30 | Same trip, 20,000 lb instead of 42,000 | The load rules at work. This needs wind of 35 mph or more to show a change. |
| 4:15 | `risk.py` | Thresholds in one place, load rules, boundary choices. |
| 4:50 | `recommend.py` | The ranking order, why No travel comes first, why average risk uses one decimal. |
| 5:30 | `weather.py`, `Forecast.at` | Why wind is interpolated and rain reads the next timestamp. |
| 6:00 | `heatField.ts` | Geometry worked out once, about 1 ms a frame. |
| 6:30 | README, known limits | No rest breaks in ETAs, long trips use car routing, free API limits. |
