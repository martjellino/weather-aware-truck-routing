# Mapbox car routing, with forced via-point detours to reach three Route Options

We need three Route Options for long (500–1500 mi) US trips, with drive duration along the geometry so we can compute an accurate ETA at each Checkpoint. OpenRouteService has an HGV profile, but on its hosted API alternatives only work for routes of 100 km or less. HERE truck routing needs a credit card. Google has no truck mode and needs billing. We chose Mapbox Directions (`driving-traffic`, `alternatives=true`, `annotations=duration,distance`). It returns up to three routes and gives a duration for every geometry pair.

## Consequences

- The routes are **not truck-legal routing**: no bridge-height, hazmat or truck-restriction handling. This is stated in the README.
- On long trips Mapbox often returns only one or two routes. We then request extra routes through a via-point: the route midpoint moved sideways by about ±10–15% of the trip distance. Candidates that mostly overlap an existing Route Option are discarded. If that still yields fewer than three, we show what we have together with a message.
- The weather side of the app does not depend on the routing provider, so moving to HERE truck later only changes the routing adapter.
