import { useState, type FormEvent } from 'react'
import { api } from '../api'

export function ForecastPage() {
  const [start, setStart] = useState(() => new Date().toISOString().slice(0, 10))
  const [end, setEnd] = useState(() => new Date(Date.now() + 90 * 86400000).toISOString().slice(0, 10))
  const [data, setData] = useState<any | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const runForecast = async (s: string, e: string) => {
    setLoading(true)
    setError('')
    try {
      setData(await api.forecast(s, e))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to generate forecast')
    } finally {
      setLoading(false)
    }
  }

  const run = (e: FormEvent) => {
    e.preventDefault()
    void runForecast(start, end)
  }

  const presetThreeMonths = () => {
    const s = new Date().toISOString().slice(0, 10)
    const e = new Date(Date.now() + 90 * 86400000).toISOString().slice(0, 10)
    setStart(s)
    setEnd(e)
    void runForecast(s, e)
  }

  return (
    <section className="page">
      <div className="page-heading with-actions">
        <div><p className="eyebrow">AI planning</p><h1>Occupancy forecast</h1></div>
        <button type="button" className="secondary-button" onClick={presetThreeMonths}>
          Next 3 months
        </button>
      </div>
      <form className="forecast-form" onSubmit={run}>
        <label>Start date<input type="date" required value={start} onChange={e => setStart(e.target.value)} /></label>
        <label>End date<input type="date" required value={end} onChange={e => setEnd(e.target.value)} /></label>
        <button className="primary-button compact" disabled={loading}>
          {loading ? 'Generating...' : 'Generate'}
        </button>
      </form>
      {error && <div className="form-error page-error">{error}</div>}
      {data && (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8, marginBottom: 12 }}>
            <span
              className="role-badge"
              style={data.ai_mode === 'llm' ? { background: '#eafaf1', color: '#1b7f4b', borderColor: '#bfe8cf' } : undefined}
            >
              Engine: {data.ai_mode === 'llm' ? `LLM (${data.model_used || 'external'})` : data.ai_mode === 'rule_based_fallback' ? 'Deterministic Fallback' : 'Deterministic Engine'}
            </span>
          </div>
          {data.ai_summary && (
            <div style={{ marginBottom: 12, padding: '10px 14px', borderRadius: 10, background: '#f5f8fd', border: '1px solid #d5e4fb', fontSize: 13 }}>
              <strong>AI Forecast Summary:</strong> {data.ai_summary}
            </div>
          )}
          <div className="stat-grid">
            <article className="stat-card"><div><p>Usable beds</p><strong>{data.total_usable_beds}</strong></div></article>
            <article className="stat-card"><div><p>Peak demand</p><strong>{data.peak_projected_demand} ({data.peak_occupancy_percentage}%)</strong></div></article>
            <article className="stat-card"><div><p>Maximum shortage</p><strong>{data.maximum_shortage}</strong></div></article>
          </div>

          <div className="table-card forecast-table" style={{ padding: '16px 20px' }}>
            <h2 style={{ margin: '0 0 12px', fontSize: 15 }}>Daily occupancy projection</h2>
            <div className="forecast-bars">
              {data.daily_forecasts.slice(0, 31).map((row: any) => {
                const pct = Math.min(Number(row.occupancy_percentage) || 0, 100)
                const isShortage = Number(row.shortage) > 0
                return (
                  <div className="forecast-bar-row" key={row.forecast_date}>
                    <span className="forecast-bar-date">{row.forecast_date}</span>
                    <div className="forecast-bar-track">
                      <div
                        className={`forecast-bar-fill ${isShortage ? 'shortage' : ''}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <span className="forecast-bar-label">
                      {row.projected_demand}/{row.usable_bed_capacity} ({row.occupancy_percentage}%)
                    </span>
                  </div>
                )
              })}
            </div>
            {data.daily_forecasts.length > 31 && (
              <p className="muted" style={{ margin: '8px 0 0', fontSize: 12 }}>
                Chart shows first 31 days; full {data.daily_forecasts.length}-day breakdown is in the table below.
              </p>
            )}
          </div>

          <div className="table-card forecast-table">
            <div className="table-scroll">
              <table>
                <thead>
                  <tr><th>Date</th><th>Existing</th><th>Hiring demand</th><th>Projected</th><th>Capacity</th><th>Available</th><th>Shortage</th><th>Occupancy</th></tr>
                </thead>
                <tbody>
                  {data.daily_forecasts.map((row: any) => (
                    <tr key={row.forecast_date}>
                      <td>{row.forecast_date}</td>
                      <td>{row.existing_occupancy}</td>
                      <td>{row.planned_hiring_demand}</td>
                      <td>{row.projected_demand}</td>
                      <td>{row.usable_bed_capacity}</td>
                      <td>{row.available_beds}</td>
                      <td>{row.shortage}</td>
                      <td>{row.occupancy_percentage}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </section>
  )
}
