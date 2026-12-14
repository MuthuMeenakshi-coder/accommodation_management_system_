import { useEffect, useState, type FormEvent } from 'react'
import { useParams, Link } from 'react-router-dom'
import { CheckCircle2, Wrench } from 'lucide-react'
import { api } from '../api'

export function QuickMaintenancePage() {
  const { roomId } = useParams<{ roomId: string }>()
  const [roomInfo, setRoomInfo] = useState<any | null>(null)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [priority, setPriority] = useState('medium')
  const [error, setError] = useState('')
  const [submitted, setSubmitted] = useState<any | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!roomId) return
    api.roomQr.get(roomId, window.location.origin)
      .then(setRoomInfo)
      .catch(err => setError(err instanceof Error ? err.message : 'Room not found.'))
  }, [roomId])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!roomId) return
    setError('')
    setLoading(true)
    try {
      const created = await api.maintenance.create({
        room_id: roomId,
        title,
        description,
        priority,
      })
      setSubmitted(created)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to submit maintenance request.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">QR quick report</p>
          <h1>{roomInfo ? `${roomInfo.building_code} · Room ${roomInfo.room_number}` : 'Room maintenance request'}</h1>
        </div>
      </div>

      {error && <div className="form-error page-error">{error}</div>}

      {submitted ? (
        <div className="empty-card">
          <h2 style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#166534' }}>
            <CheckCircle2 size={20} /> Request submitted
          </h2>
          <p>Your maintenance ticket <strong>{submitted.title}</strong> is now <strong>{submitted.status}</strong>.</p>
          <Link className="primary-button compact" style={{ textDecoration: 'none', display: 'inline-flex', marginTop: 8 }} to="/maintenance">
            View my maintenance requests
          </Link>
        </div>
      ) : (
        <form className="data-form" onSubmit={submit}>
          {roomInfo && (
            <div style={{ gridColumn: '1 / -1', fontSize: 13, color: '#5d6b82' }}>
              Location: <strong>{roomInfo.building_name}</strong> · Floor {roomInfo.floor_number} · Room {roomInfo.room_number}
            </div>
          )}
          <label style={{ gridColumn: 'span 2' }}>
            Issue title
            <input required minLength={3} value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. AC not cooling" />
          </label>
          <label>
            Priority
            <select value={priority} onChange={e => setPriority(e.target.value)}>
              <option value="low">low</option>
              <option value="medium">medium</option>
              <option value="high">high</option>
              <option value="urgent">urgent</option>
            </select>
          </label>
          <label style={{ gridColumn: '1 / -1' }}>
            Description
            <textarea required minLength={5} value={description} onChange={e => setDescription(e.target.value)} placeholder="Describe the maintenance issue..." />
          </label>
          <div className="form-actions">
            <button className="primary-button compact" disabled={loading || !roomId}>
              <Wrench size={15} /> {loading ? 'Submitting...' : 'Submit request'}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
