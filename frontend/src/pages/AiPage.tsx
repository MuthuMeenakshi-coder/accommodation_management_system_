import { useEffect, useState, type FormEvent } from 'react'
import { Sparkles } from 'lucide-react'
import { api } from '../api'

export function AiPage() {
  const [query, setQuery] = useState('Find two available beds in building Alpha for male employees')
  const [searchResult, setSearchResult] = useState<any | null>(null)
  const [employees, setEmployees] = useState<any[]>([])
  const [employeeId, setEmployeeId] = useState('')
  const [startDate, setStartDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [recommendations, setRecommendations] = useState<any | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.employees.list({ employment_status: 'active', limit: 100 })
      .then(setEmployees)
      .catch(() => {})
  }, [])

  const runSearch = async (event: FormEvent) => {
    event.preventDefault()
    setError('')
    setSearchResult(null)
    try {
      setSearchResult(await api.ai.search({ query, start_date: startDate || null }))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Search failed.')
    }
  }

  const runRecommend = async (event: FormEvent) => {
    event.preventDefault()
    setError('')
    setRecommendations(null)
    try {
      setRecommendations(await api.ai.recommendBeds({ employee_id: employeeId, start_date: startDate }))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Recommendation failed.')
    }
  }

  return (
    <section className="page">
      <div className="page-heading"><div><p className="eyebrow">AI assisted</p><h1>Smart accommodation search</h1></div></div>
      {error && <div className="form-error page-error">{error}</div>}
      <div className="table-card" style={{ marginBottom: '1.5rem', padding: '20px' }}>
        <h2 style={{ margin: '0 0 12px', fontSize: 16 }}>Natural-language search</h2>
        <form className="data-form" onSubmit={runSearch} style={{ border: 'none', padding: 0, marginBottom: 0 }}>
          <label style={{ gridColumn: 'span 2' }}>
            Query
            <input value={query} onChange={e => setQuery(e.target.value)} minLength={5} required />
          </label>
          <label>From date<input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} /></label>
          <div className="form-actions"><button className="primary-button compact"><Sparkles size={15} /> Search beds</button></div>
        </form>
        {searchResult && (
          <>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8, marginTop: 12 }}>
              <span
                className="role-badge"
                style={searchResult.ai_mode === 'llm' ? { background: '#eafaf1', color: '#1b7f4b', borderColor: '#bfe8cf' } : undefined}
              >
                Engine: {searchResult.ai_mode === 'llm' ? `LLM (${searchResult.model_used || 'external'})` : searchResult.ai_mode === 'rule_based_fallback' ? 'Rule-Based Fallback' : 'Rule-Based Engine'}
              </span>
            </div>
            {searchResult.ai_summary && (
              <div style={{ marginTop: 10, padding: '10px 14px', borderRadius: 10, background: '#f5f8fd', border: '1px solid #d5e4fb', fontSize: 13 }}>
                <strong>AI Summary:</strong> {searchResult.ai_summary}
              </div>
            )}
            <p className="muted" style={{ marginTop: 10 }}>
              Filters applied: {Object.entries(searchResult.filters_applied || {}).filter(([, v]) => v !== null && v !== undefined && v !== '').map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : String(v)}`).join(' · ') || 'none'}
            </p>
            <div className="table-scroll">
              <table>
                <thead><tr><th>Building</th><th>Floor</th><th>Room</th><th>Bed</th><th>Rent</th></tr></thead>
                <tbody>
                  {searchResult.results.length === 0
                    ? <tr><td colSpan={5} className="table-state">No available beds matched</td></tr>
                    : searchResult.results.map((row: any) => (
                      <tr key={row.bed_id}>
                        <td>{row.building_code}</td><td>{row.floor_number}</td><td>{row.room_number}</td><td>{row.bed_number}</td><td>{row.monthly_rent ?? '—'}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
      <div className="table-card" style={{ padding: '20px' }}>
        <h2 style={{ margin: '0 0 12px', fontSize: 16 }}>Bed recommendations</h2>
        <form className="data-form" onSubmit={runRecommend} style={{ border: 'none', padding: 0, marginBottom: 0 }}>
          <label style={{ gridColumn: 'span 2' }}>
            Employee
            <select required value={employeeId} onChange={e => setEmployeeId(e.target.value)}>
              <option value="">Select active employee...</option>
              {employees.map(emp => (
                <option key={emp.id} value={emp.id}>
                  {emp.employee_code} — {emp.first_name} {emp.last_name || ''} ({emp.department} · {emp.gender})
                </option>
              ))}
            </select>
          </label>
          <label>From date<input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} required /></label>
          <div className="form-actions"><button className="primary-button compact">Recommend beds</button></div>
        </form>
        {recommendations && (
          <>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8, marginTop: 12 }}>
              <span
                className="role-badge"
                style={recommendations.ai_mode === 'llm' ? { background: '#eafaf1', color: '#1b7f4b', borderColor: '#bfe8cf' } : undefined}
              >
                Engine: {recommendations.ai_mode === 'llm' ? `LLM (${recommendations.model_used || 'external'})` : recommendations.ai_mode === 'rule_based_fallback' ? 'Rule-Based Fallback' : 'Rule-Based Engine'}
              </span>
            </div>
            {recommendations.ai_summary && (
              <div style={{ marginTop: 10, padding: '10px 14px', borderRadius: 10, background: '#f5f8fd', border: '1px solid #d5e4fb', fontSize: 13 }}>
                <strong>AI Recommendation Summary:</strong> {recommendations.ai_summary}
              </div>
            )}
            <p className="muted" style={{ marginTop: 10 }}>
              {recommendations.count} eligible bed(s) ranked for this employee. Scores are preferences; eligibility is enforced by the backend.
            </p>
            <div className="table-scroll">
              <table>
                <thead><tr><th>Bed</th><th>Location</th><th>Score</th><th>Reasons</th></tr></thead>
                <tbody>
                  {recommendations.recommendations.length === 0
                    ? <tr><td colSpan={4} className="table-state">No eligible beds</td></tr>
                    : recommendations.recommendations.map((row: any) => (
                      <tr key={row.bed_id}>
                        <td><strong>{row.bed_number}</strong><div className="cell-subtitle">{row.bed_id}</div></td>
                        <td>{row.building_code} · Floor {row.floor_number} · Room {row.room_number}</td>
                        <td>{row.score}/100</td>
                        <td>{row.reasons.join(', ')}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </section>
  )
}
