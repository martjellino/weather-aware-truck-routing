# Weather-Aware Truck Routing

Helps a truck driver choose the safest of several route options between two places, by forecasting the weather the truck will meet at each point along each route given its load and departure time.

## Language

### Trip input

**Trip Request**:
The driver's question: origin, destination, departure time (origin-local), Load Weight and Sampling Interval.
_Avoid_: Query, search, job

**Load Weight**:
The weight of the cargo plus truck, in pounds (lb).
_Avoid_: Cargo, payload, tonnage

**Sampling Interval**:
The spacing between Checkpoints along a route, chosen by the driver: 10, 25 or 50 miles. Default is 25.
_Avoid_: Step, resolution, granularity

### Routes and checkpoints

**Route Option**:
One of the candidate paths between origin and destination, three per Trip Request. It comes either from the routing provider or from a forced via-point detour.
_Avoid_: Alternative, path, itinerary

**Checkpoint**:
A point on a Route Option, placed every Sampling Interval, where the weather is sampled at the truck's ETA there.
_Avoid_: Sample point, waypoint, stop

**Checkpoint Segment**:
The stretch of route a Checkpoint stands for. Its length counts toward the Risk Miles of that Checkpoint's Risk Level. The final segment may be shorter than the Sampling Interval.
_Avoid_: Leg, section

**ETA**:
The time the truck reaches a Checkpoint: the departure time plus the provider's cumulative drive duration. No rest breaks are added.
_Avoid_: Arrival, timestamp

### Risk

**Risk Level**:
The ordered scale Low < Moderate < High < Severe < No Travel, with scores 0–4.
_Avoid_: Severity, danger, rating

**Condition Level**:
The Risk Level of a single weather condition (sustained wind, rain rate, or snowfall rate), taken from the threshold table. Each band includes its lower bound.
_Avoid_: Sub-risk

**Load Rule**:
A rule that raises the wind Condition Level for heavy loads: 45–54 mph with more than 30,000 lb becomes No Travel, and 35–44 mph with more than 40,000 lb becomes Severe. Load Rules never lower a level and never affect rain or snow.
_Avoid_: Weight penalty

**Checkpoint Risk**:
The worst Condition Level at a Checkpoint, after the Load Rules are applied.
_Avoid_: Combined risk, score

**Risk Miles**:
For a Route Option and a Risk Level, the total length of the Checkpoint Segments at that level (for example "Severe miles").
_Avoid_: Exposure, distance at risk

**Average Risk**:
The mile-weighted mean of Checkpoint Risk scores over a Route Option. Checkpoints with no forecast are left out.
_Avoid_: Mean score, risk index

### Recommendation

**Recommended Route**:
The Route Option that ranks best on these keys, in order: fewest No Travel miles, fewest Severe miles, fewest High miles, lowest Average Risk, shortest travel time.
_Avoid_: Best route, safest route, winner

**No Safe Route**:
The state in which every Route Option has some No Travel miles. A Recommended Route is still named, together with a warning to consider delaying departure.
_Avoid_: Blocked, impassable

### Heatmap

**Trip Corridor**:
The area within about 25 miles of any Route Option, divided into forecast grid cells.
_Avoid_: Buffer, region, bounding box

**Forecast Hour**:
An offset of 0–48 hours from departure, chosen on the slider, that sets which time the heatmap shows.
_Avoid_: Frame, timestep
