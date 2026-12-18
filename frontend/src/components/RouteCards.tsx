import type { RouteOption, TripPlan } from '../api/types'
import { formatDuration, formatInZone, formatMiles } from '../lib/format'
import { LEVELS, LEVEL_LABEL, levelColor } from '../lib/risk'

interface Props {
  plan: TripPlan
  selected: number
  onSelect: (index: number) => void
}

function RiskBar({ route }: { route: RouteOption }) {
  const total = route.distance_miles || 1
  return (
    <div className="risk-bar" aria-hidden>
      {LEVELS.map((l) =>
        route.risk_miles[l] > 0 ? (
          <span key={l} style={{ flexGrow: route.risk_miles[l] / total, background: levelColor(l) }} />
        ) : null,
      )}
      {route.no_data_miles > 0 && (
        <span className="no-data" style={{ flexGrow: route.no_data_miles / total }} />
      )}
    </div>
  )
}

function RouteCard({
  route,
  recommended,
  selected,
  plan,
  onSelect,
}: {
  route: RouteOption
  recommended: boolean
  selected: boolean
  plan: TripPlan
  onSelect: () => void
}) {
  const last = route.checkpoints.at(-1)
  const rows = LEVELS.filter((l) => l !== 'low' && route.risk_miles[l] > 0)
  return (
    <button
      type="button"
      className={`route-card${selected ? ' selected' : ''}${recommended ? ' recommended' : ''}`}
      onClick={onSelect}
      aria-pressed={selected}
    >
      <div className="route-card-head">
        <span className="rank">#{route.rank}</span>
        <span className="route-name">{route.summary || `Route ${route.index + 1}`}</span>
        {recommended && <span className="badge rec">Recommended</span>}
        {route.is_detour && (
          <span className="badge detour" title="Forced via-point alternative (provider returned fewer than 3 routes)">
            Detour
          </span>
        )}
      </div>
      <div className="route-stats">
        <span>{formatDuration(route.duration_seconds)}</span>
        <span>{formatMiles(route.distance_miles)}</span>
        {last && <span title="ETA at destination">Arrive {formatInZone(last.eta, last.timezone)}</span>}
      </div>
      <RiskBar route={route} />
      <dl className="risk-miles">
        {rows.length === 0 && route.no_data_miles === 0 && (
          <div>
            <dt>
              <i style={{ background: levelColor('low') }} /> All Low
            </dt>
            <dd>{formatMiles(route.risk_miles.low)}</dd>
          </div>
        )}
        {rows.map((l) => (
          <div key={l}>
            <dt>
              <i style={{ background: levelColor(l) }} /> {LEVEL_LABEL[l]}
            </dt>
            <dd>{formatMiles(route.risk_miles[l], 1)}</dd>
          </div>
        ))}
        {route.no_data_miles > 0 && (
          <div>
            <dt>
              <i style={{ background: levelColor(null) }} /> No forecast
            </dt>
            <dd>{formatMiles(route.no_data_miles, 1)}</dd>
          </div>
        )}
        <div>
          <dt>Avg risk (0–4)</dt>
          <dd>{route.average_risk === null ? 'n/a' : route.average_risk.toFixed(2)}</dd>
        </div>
      </dl>
      {plan.interval_mi && (
        <small className="muted">
          {route.checkpoints.length} checkpoints · every {plan.interval_mi} mi
        </small>
      )}
    </button>
  )
}

export function RouteCards({ plan, selected, onSelect }: Props) {
  const ordered = [...plan.routes].sort((a, b) => a.rank - b.rank)
  return (
    <section className="route-cards" aria-label="Route options">
      <p className="ranking-note muted">
        Ranked by fewest No Travel → Severe → High miles, then lowest average risk, then shortest time.
      </p>
      {ordered.map((r) => (
        <RouteCard
          key={r.index}
          route={r}
          plan={plan}
          recommended={r.index === plan.recommended}
          selected={r.index === selected}
          onSelect={() => onSelect(r.index)}
        />
      ))}
    </section>
  )
}
