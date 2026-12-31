# Five-minute demo

Run `./start-demo.ps1` from PowerShell, then open `http://localhost:5173/#home`.
The launcher copies `dev.db` into a new temporary directory and points the API at that copy. It leaves the root database untouched. Press Ctrl+C to stop the two servers; their logs and the temporary copy remain in the printed directory.

1. **Welcome and Explore (45 seconds):** start on Home, switch to Tamil and back to English (translation awaits review), point out the synthetic data note and choose **Take a tour**. Select **Next**, then **Skip tour** on Explore. Alternatively, select **Explore the map** on Home. Now choose a locality on the map. Explain that the displayed price data is synthetic and show the evidence key.
2. **Valuate (60 seconds):** click **Fill with a sample plot**, then estimate. In **Buy Check**, fill the sample and check the plot. Show total cost divided by the unverified floor area limit, distinct from the footprint. Change the area to show a mismatch. Show the model version, held-out error and uncertainty warning. Explain that an estimate is not a sale price.
3. **Compare and What-If (60 seconds):** compare two example plots, then change one assumption in What-If. Explain that project effects are scenarios, not predictions of official action.
4. **Plan (90 seconds):** trace an invented plot or use the rectangular sample, add a room, and switch between 2D and the visual 3D house. Set north clockwise from plan top in 3D. Compare morning and afternoon shadows with the date and solar time sliders. Say that irregular plots have **rules not checked** and the house is not a construction drawing.
5. **Verify and Data (45 seconds):** show the document confirmation flow without entering personal details, then show source labels on Data. The Metro item is a news report, not an official notice. Do not run live portal checks during this demo.

Use **Take a tour** if you want the app to lead you through these screens. Sample values are filled only when you click their buttons.

For a fresh temporary database instead of the copied demo data, create a temporary path and run `scripts/reset_demo.py --db-path <temporary-path>`. That path gets Alembic migrations, then the city-scope migration, then synthetic seed records. Fresh synthetic data does not contain the approved news item in the existing database and is not the source for the 15 golden response check.
