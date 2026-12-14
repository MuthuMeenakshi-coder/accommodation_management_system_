import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { ExternalLink, QrCode } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, listAll } from '../api'
import { useAuth } from '../AuthContext'

export function MaintenancePage() {
  const { user } = useAuth()
  const canManage = user?.role === 'admin' || user?.role === 'accommodation_manager'
  const isResident = user?.role === 'resident'

  const [rows, setRows] = useState<any[]>([])
  const [rooms, setRooms] = useState<any[]>([])
  const [floors, setFloors] = useState<any[]>([])
  const [buildings, setBuildings] = useState<any[]>([])
  const [assignees, setAssignees] = useState<any[]>([])
  const [myRoomQrs, setMyRoomQrs] = useState<any[]>([])

  const [statusFilter, setStatusFilter] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [show, setShow] = useState(false)
  const [assigningId, setAssigningId] = useState<string | null>(null)
  const [assigneeId, setAssigneeId] = useState('')
  const [resolving, setResolving] = useState<{ id: string; status: string } | null>(null)
  const [resolutionNotes, setResolutionNotes] = useState('')
  const [form, setForm] = useState({ room_id: '', title: '', description: '', priority: 'medium' })

  const refresh = useCallback(async () => {
    try {
      setRows(await api.maintenance.list({ status: statusFilter || undefined, limit: 100 }))
      setError('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load requests')
    }
  }, [statusFilter])

  useEffect(() => {
    void refresh()
  }, [refresh])

  useEffect(() => {
    const loadRef = async () => {
      try {
        const [b, f, r] = await Promise.all([
          listAll(api.buildings.list),
          listAll(api.floors.list),
          listAll(api.rooms.list),
        ])
        setBuildings(b)
        setFloors(f)
        setRooms(r)
        if (canManage) {
          setAssignees(await api.maintenance.assignees())
        }
        if (isResident) {
          const qrRooms = await api.roomQr.myRoom(window.location.origin)
          setMyRoomQrs(qrRooms)
          if (qrRooms[0]?.room_id) {
            setForm(prev => (prev.room_id ? prev : { ...prev, room_id: qrRooms[0].room_id }))
          }
        }
      } catch {
        // Ignore lookup error
      }
    }
    void loadRef()
  }, [canManage, isResident])

  const buildingMap = useMemo(() => new Map(buildings.map(b => [b.id, b])), [buildings])
  const floorMap = useMemo(() => new Map(floors.map(f => [f.id, f])), [floors])
  const roomMap = useMemo(() => new Map(rooms.map(r => [r.id, r])), [rooms])
  const assigneeMap = useMemo(() => new Map(assignees.map(a => [a.id, a])), [assignees])

  const formatRoom = (roomId: string) => {
    const r = roomMap.get(roomId)
    if (!r) return roomId
    const f = floorMap.get(r.floor_id)
    const b = f ? buildingMap.get(f.building_id) : undefined
    return `${b ? b.code : ''} · Floor ${f ? f.floor_number : '?'} · Room ${r.room_number}`
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setSuccess('')
    try {
      await api.maintenance.create(form)
      setShow(false)
      setForm({ room_id: '', title: '', description: '', priority: 'medium' })
      setSuccess('Maintenance request submitted.')
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create request')
    }
  }

  const handleStatusSelect = async (id: string, value: string) => {
    if (value === 'resolved' || value === 'rejected') {
      setResolving({ id, status: value })
      setResolutionNotes('')
      return
    }
    setError('')
    setSuccess('')
    try {
      await api.maintenance.updateStatus(id, { status: value })
      setSuccess(`Status updated to ${value.replaceAll('_', ' ')}.`)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update request')
    }
  }

  const submitStatusWithNotes = async (e: FormEvent) => {
    e.preventDefault()
    if (!resolving) return
    setError('')
    setSuccess('')
    try {
      await api.maintenance.updateStatus(resolving.id, {
        status: resolving.status,
        resolution_notes: resolutionNotes.trim(),
      })
      setResolving(null)
      setResolutionNotes('')
      setSuccess('Maintenance request updated.')
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update request')
    }
  }

  const submitAssign = async (e: FormEvent) => {
    e.preventDefault()
    if (!assigningId || !assigneeId.trim()) return
    setError('')
    setSuccess('')
    try {
      await api.maintenance.assign(assigningId, { assigned_to: assigneeId.trim() })
      setAssigningId(null)
      setAssigneeId('')
      setSuccess('Technician assigned.')
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to assign request')
    }
  }

  const statusColor: Record<string, string> = {
    open: '#d77a29', assigned: '#2e73d2', in_progress: '#27966b',
    resolved: '#27966b', closed: '#758198', rejected: '#b42318',
  }

  return (
    <section className="page">
      <div className="page-heading with-actions">
        <div><p className="eyebrow">Service desk</p><h1>Maintenance</h1></div>
        <div className="actions">
          <select
            className="filter-select"
            value={statusFilter}
            onChange={e => setStatusFilter(e.target.value)}
            aria-label="Filter maintenance requests by status"
          >
            <option value="">All statuses</option>
            <option value="open">Open</option>
            <option value="assigned">Assigned</option>
            <option value="in_progress">In progress</option>
            <option value="resolved">Resolved</option>
            <option value="closed">Closed</option>
            <option value="rejected">Rejected</option>
          </select>
          <button className="primary-button compact" onClick={() => setShow(true)}>New request</button>
        </div>
      </div>

      {error && <div className="form-error page-error">{error}</div>}
      {success && <div className="form-success page-error">{success}</div>}

      {show && (
        <form className="data-form" onSubmit={submit}>
          <label>
            Room
            <select required value={form.room_id} onChange={e => setForm({ ...form, room_id: e.target.value })}>
              <option value="">Select room...</option>
              {rooms.filter(r => r.status !== 'inactive').map(r => (
                <option key={r.id} value={r.id}>{formatRoom(r.id)}</option>
              ))}
            </select>
          </label>
          <label>Title<input required minLength={3} value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} /></label>
          <label>Priority
            <select value={form.priority} onChange={e => setForm({ ...form, priority: e.target.value })}>
              <option value="low">low</option><option value="medium">medium</option><option value="high">high</option><option value="urgent">urgent</option>
            </select>
          </label>
          <label style={{ gridColumn: '1 / -1' }}>
            Description
            <textarea required minLength={5} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} />
          </label>
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={() => setShow(false)}>Cancel</button>
            <button className="primary-button compact">Submit</button>
          </div>
        </form>
      )}

      {assigningId && canManage && (
        <form className="data-form" onSubmit={submitAssign} style={{ marginBottom: 12 }}>
          <label>
            Assign to Technician / Manager
            <select required value={assigneeId} onChange={e => setAssigneeId(e.target.value)}>
              <option value="">Select staff assignee...</option>
              {assignees.map(a => (
                <option key={a.id} value={a.id}>
                  {a.full_name} ({a.email} · {a.role.replaceAll('_', ' ')})
                </option>
              ))}
            </select>
          </label>
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={() => { setAssigningId(null); setAssigneeId('') }}>Cancel</button>
            <button className="primary-button compact">Assign</button>
          </div>
        </form>
      )}

      {resolving && canManage && (
        <form className="data-form" onSubmit={submitStatusWithNotes} style={{ marginBottom: 12 }}>
          <label style={{ gridColumn: '1 / -1' }}>
            Resolution / Rejection notes ({resolving.status})
            <textarea
              required
              minLength={3}
              value={resolutionNotes}
              onChange={e => setResolutionNotes(e.target.value)}
              placeholder="Describe the fix or reason..."
            />
          </label>
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={() => setResolving(null)}>Cancel</button>
            <button className="primary-button compact">Confirm {resolving.status}</button>
          </div>
        </form>
      )}

      {isResident && myRoomQrs.length > 0 && (
        <div className="qr-building-group" style={{ marginBottom: 18 }}>
          <div className="qr-building-header" style={{ marginBottom: 12, paddingBottom: 10 }}>
            <div className="qr-building-title">
              <QrCode size={20} color="#2e73d2" />
              <div>
                <p className="eyebrow" style={{ marginBottom: 2 }}>Resident self-service</p>
                <h2>My room QR code</h2>
              </div>
            </div>
          </div>
          <div className="qr-grid">
            {myRoomQrs.map(room => (
              <article className="qr-card" key={room.room_id}>
                <div className="qr-meta">
                  <p className="eyebrow">{room.building_code} · Floor {room.floor_number}</p>
                  <h3>Room {room.room_number}</h3>
                  <span className="muted" style={{ fontSize: 12, marginBottom: 0 }}>
                    {room.room_type} · {room.gender_policy} · cap {room.capacity}
                  </span>
                </div>
                <Link
                  className="qr-svg-box"
                  to={`/quick-maintenance/${room.room_id}`}
                  title="Click to open quick maintenance complaint form"
                  dangerouslySetInnerHTML={{ __html: room.svg }}
                />
                <div className="row-actions" style={{ justifyContent: 'center', width: '100%' }}>
                  <Link className="qr-test-link" to={`/quick-maintenance/${room.room_id}`}>
                    <ExternalLink size={14} /> Report complaint via QR
                  </Link>
                </div>
                {window.location.hostname === 'localhost' && (
                  <span className="muted" style={{ fontSize: 11, marginBottom: 0 }}>
                    Click QR above or open via your machine&apos;s LAN IP to scan from a phone.
                  </span>
                )}
              </article>
            ))}
          </div>
        </div>
      )}

      <div className="table-card">
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Title</th><th>Room</th>{canManage && <th>Reported by</th>}<th>Priority</th><th>Status</th><th>Assigned to</th>
                {canManage && <th>Actions</th>}
              </tr>
            </thead>
            <tbody>
              {rows.length === 0
                ? <tr><td colSpan={canManage ? 7 : 5} className="table-state">No maintenance requests</td></tr>
                : rows.map(row => {
                  const assignee = row.assigned_to ? assigneeMap.get(row.assigned_to) : null
                  return (
                    <tr key={row.id}>
                      <td>
                        <strong>{row.title}</strong>
                        <div className="cell-subtitle">{row.description}</div>
                        {row.resolution_notes && <div className="cell-subtitle">Note: {row.resolution_notes}</div>}
                      </td>
                      <td>{formatRoom(row.room_id)}</td>
                      {canManage && (
                        <td>
                          <strong>{row.reporter_name || 'Resident'}</strong>
                          {row.reporter_email && <div className="cell-subtitle">{row.reporter_email}</div>}
                        </td>
                      )}
                      <td>{row.priority}</td>
                      <td>
                        <span className="status-chip" style={{ background: `${statusColor[row.status] || '#758198'}18`, color: statusColor[row.status] || '#758198' }}>
                          {row.status?.replaceAll('_', ' ')}
                        </span>
                      </td>
                      <td>{assignee ? assignee.full_name : (row.assigned_to ?? '—')}</td>
                      {canManage && (
                        <td className="row-actions">
                          {(row.status === 'open' || row.status === 'assigned') && (
                            <button onClick={() => { setAssigningId(row.id); setAssigneeId(row.assigned_to ?? '') }}>
                              Assign
                            </button>
                          )}
                          <select defaultValue="" onChange={e => { if (e.target.value) void handleStatusSelect(row.id, e.target.value); e.target.value = '' }}>
                            <option value="" disabled>Change status</option>
                            <option value="open">open</option>
                            <option value="assigned">assigned</option>
                            <option value="in_progress">in progress</option>
                            <option value="resolved">resolved</option>
                            <option value="closed">closed</option>
                            <option value="rejected">rejected</option>
                          </select>
                        </td>
                      )}
                    </tr>
                  )
                })
              }
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}
