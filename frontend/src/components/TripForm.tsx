import { useState, type FormEvent } from 'react'
import type { Place, TripRequest } from '../api/types'
import { defaultDepartureLocal } from '../lib/format'
import { PlaceInput } from './PlaceInput'

interface Props {
  loading: boolean
  onSubmit: (req: TripRequest) => void
}

export function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)
  const [departure, setDeparture] = useState(defaultDepartureLocal())
  const [load, setLoad] = useState('40000')
  const [sampling, setSampling] = useState<TripRequest['interval_mi']>(25)

  const loadNum = Number(load)
  const valid = !!origin && !!destination && !!departure && load !== '' && loadNum >= 0 && loadNum <= 200_000

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!valid) return
    onSubmit({
      origin: origin!,
      destination: destination!,
      departure_local: departure,
      load_lb: loadNum,
      interval_mi: sampling,
    })
  }

  return (
    <form className="trip-form" onSubmit={submit}>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} placeholder="e.g. Denver, CO" />
      <PlaceInput
        label="Destination"
        value={destination}
        onChange={setDestination}
        placeholder="e.g. Chicago, IL"
      />
      <div className="field">
        <label htmlFor="departure">
          Departure <span className="muted">(local time at origin)</span>
        </label>
        <input
          id="departure"
          type="datetime-local"
          value={departure}
          onChange={(e) => setDeparture(e.target.value)}
          required
        />
      </div>
      <div className="row">
        <div className="field">
          <label htmlFor="load">Load weight (lb)</label>
          <input
            id="load"
            type="number"
            inputMode="numeric"
            min={0}
            max={200000}
            step={500}
            value={load}
            onChange={(e) => setLoad(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="interval">Checkpoint every</label>
          <select
            id="interval"
            value={sampling}
            onChange={(e) => setSampling(Number(e.target.value) as TripRequest['interval_mi'])}
          >
            <option value={10}>10 mi</option>
            <option value={25}>25 mi</option>
            <option value={50}>50 mi</option>
          </select>
        </div>
      </div>
      <button type="submit" className="primary" disabled={!valid || loading}>
        {loading ? 'Planning…' : 'Find safest route'}
      </button>
    </form>
  )
}
