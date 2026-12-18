import { useEffect, useId, useState } from 'react'
import { api } from '../api/client'
import type { Place } from '../api/types'

interface Props {
  label: string
  value: Place | null
  onChange: (p: Place | null) => void
  placeholder?: string
}

/** Address autocomplete. A place counts only once picked from the list, so it
 * is never an ambiguous free-text address. */
export function PlaceInput({ label, value, onChange, placeholder }: Props) {
  const id = useId()
  const [text, setText] = useState(value?.name ?? '')
  const [results, setResults] = useState<Place[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [error, setError] = useState<string | null>(null)

  // Follow the selected place when the parent changes it (adjust state during
  // render rather than in an effect).
  const [prevValue, setPrevValue] = useState(value)
  if (value !== prevValue) {
    setPrevValue(value)
    setText(value?.name ?? '')
  }

  useEffect(() => {
    const q = text.trim()
    if ((value && value.name === text) || q.length < 3) return
    const ctrl = new AbortController()
    const t = window.setTimeout(() => {
      api
        .geocode(q, ctrl.signal)
        .then((r) => {
          setResults(r.results)
          setActive(0)
          setOpen(true)
          setError(null)
        })
        .catch((e: Error) => {
          if (e.name !== 'AbortError') setError(e.message)
        })
    }, 250)
    return () => {
      ctrl.abort()
      window.clearTimeout(t)
    }
  }, [text, value])

  const shown = text.trim().length >= 3 ? results : []

  const pick = (p: Place) => {
    onChange(p)
    setText(p.name)
    setOpen(false)
  }

  return (
    <div className="field place-input">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={text}
        placeholder={placeholder}
        autoComplete="off"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-invalid={!!text && !value}
        onChange={(e) => {
          setText(e.target.value)
          if (value) onChange(null)
        }}
        onFocus={() => shown.length > 0 && !value && setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (!open || shown.length === 0) return
          if (e.key === 'ArrowDown') {
            e.preventDefault()
            setActive((a) => Math.min(shown.length - 1, a + 1))
          } else if (e.key === 'ArrowUp') {
            e.preventDefault()
            setActive((a) => Math.max(0, a - 1))
          } else if (e.key === 'Enter') {
            e.preventDefault()
            pick(shown[active])
          } else if (e.key === 'Escape') {
            setOpen(false)
          }
        }}
      />
      {open && shown.length > 0 && (
        <ul id={`${id}-list`} role="listbox" className="suggestions">
          {shown.map((r, i) => (
            <li
              key={`${r.name}-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? 'active' : undefined}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(r)}
            >
              {r.name}
            </li>
          ))}
        </ul>
      )}
      {error && <small className="field-error">{error}</small>}
      {!error && text.trim().length >= 3 && !value && !open && (
        <small className="field-hint">Pick an address from the list.</small>
      )}
    </div>
  )
}
