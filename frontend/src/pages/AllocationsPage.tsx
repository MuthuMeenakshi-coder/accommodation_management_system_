import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { api, listAll } from '../api'
import { useAuth } from '../AuthContext'

export function AllocationsPage() {
  const { user } = useAuth()
  const canManage = user?.role === 'admin' || user?.role === 'accommodation_manager'

  const [rows, setRows] = useState<any[]>([])
  const [employees, setEmployees] = useState<any[]>([])
  const [beds, setBeds] = useState<any[]>([])
  const [rooms, setRooms] = useState<any[]>([])
  const [floors, setFloors] = useState<any[]>([])
  const [buildings, setBuildings] = useState<any[]>([])

  const [statusFilter, setStatusFilter] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [show, setShow] = useState(false)
  const [transferringId, setTransferringId] = useState<string | null>(null)
  const [transferForm, setTransferForm] = useState({ new_bed_id: '', transfer_reason: '', notes: '' })
  const [form, setForm] = useState({ employee_id: '', bed_id: '', start_date: '', end_date: '', notes: '' })

  const refresh = useCallback(async () => {
    try {
      const allocs = await api.allocations.list({ status: statusFilter || undefined, limit: 100 })
      setRows(allocs)
      setError('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load allocations')
    }
  }, [statusFilter])

  useEffect(() => {
    void refresh()
  }, [refresh])

  useEffect(() => {
    const loadRefData = async () => {
      try {
        const [b, f, r, bd] = await Promise.all([
          listAll(api.buildings.list),
          listAll(api.floors.list),
          listAll(api.rooms.list),
          listAll(api.beds.list),
        ])
        setBuildings(b)
        setFloors(f)
        setRooms(r)
        setBeds(bd)
        if (canManage) {
          setEmployees(await api.employees.list({ employment_status: 'active', limit: 100 }))
        }
      } catch {
        // Non-fatal for table display
      }
    }
    void loadRefData()
  }, [canManage])

  const employeeMap = useMemo(() => new Map(employees.map(e => [e.id, e])), [employees])
  const buildingMap = useMemo(() => new Map(buildings.map(b => [b.id, b])), [buildings])
  const floorMap = useMemo(() => new Map(floors.map(f => [f.id, f])), [floors])
  const roomMap = useMemo(() => new Map(rooms.map(r => [r.id, r])), [rooms])
  const bedMap = useMemo(() => new Map(beds.map(b => [b.id, b])), [beds])

  const formatBedLabel = (bedId: string) => {
    const bed = bedMap.get(bedId)
    if (!bed) return bedId
    const room = roomMap.get(bed.room_id)
    const floor = room ? floorMap.get(room.floor_id) : undefined
    const building = floor ? buildingMap.get(floor.building_id) : undefined
    return `${building ? building.code : ''} · Rm ${room ? room.room_number : '?'} · Bed ${bed.bed_number} (₹${bed.monthly_rent})`
  }

  const availableBedOptions = beds.filter(b => b.status === 'available')

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setSuccess('')
    try {
      await api.allocations.create({
        ...form,
        end_date: form.end_date || null,
        notes: form.notes || null,
      })
      setShow(false)
      setForm({ employee_id: '', bed_id: '', start_date: '', end_date: '', notes: '' })
      setSuccess('Allocation reserved successfully.')
      const updatedBeds = await listAll(api.beds.list)
      setBeds(updatedBeds)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create allocation')
    }
  }

  const action = async (id: string, name: 'checkIn' | 'checkOut' | 'cancel', body: any = {}) => {
    setError('')
    setSuccess('')
    try {
      await api.allocations[name](id, body)
      setSuccess(`Allocation ${name} completed.`)
      const updatedBeds = await listAll(api.beds.list)
      setBeds(updatedBeds)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Allocation action failed')
    }
  }

  const submitTransfer = async (e: FormEvent) => {
    e.preventDefault()
    if (!transferringId) return
    setError('')
    setSuccess('')
    try {
      await api.allocations.transfer(transferringId, {
        new_bed_id: transferForm.new_bed_id,
        transfer_reason: transferForm.transfer_reason,
        notes: transferForm.notes || null,
      })
      setTransferringId(null)
      setTransferForm({ new_bed_id: '', transfer_reason: '', notes: '' })
      setSuccess('Transfer completed.')
      const updatedBeds = await listAll(api.beds.list)
      setBeds(updatedBeds)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to transfer allocation')
    }
  }

  return (
    <section className="page">
      <div className="page-heading with-actions">
        <div>
          <p className="eyebrow">Accommodation lifecycle</p>
          <h1>{canManage ? 'Allocations' : 'My allocations'}</h1>
        </div>
        <div className="actions">
          <select
            className="filter-select"
            value={statusFilter}
            onChange={e => setStatusFilter(e.target.value)}
            aria-label="Filter allocations by status"
          >
            <option value="">All statuses</option>
            <option value="reserved">Reserved</option>
            <option value="active">Active</option>
            <option value="checked_out">Checked out</option>
            <option value="transferred">Transferred</option>
            <option value="cancelled">Cancelled</option>
          </select>
          {canManage && (
            <button className="primary-button compact" onClick={() => setShow(true)}>
              New allocation
            </button>
          )}
        </div>
      </div>

      {error && <div className="form-error page-error">{error}</div>}
      {success && <div className="form-success page-error">{success}</div>}

      {show && canManage && (
        <form className="data-form" onSubmit={submit}>
          <label>
            Employee
            <select
              required
              value={form.employee_id}
              onChange={e => setForm({ ...form, employee_id: e.target.value })}
            >
              <option value="">Select active employee...</option>
              {employees.map(emp => (
                <option key={emp.id} value={emp.id}>
                  {emp.employee_code} — {emp.first_name} {emp.last_name || ''} ({emp.gender} · {emp.department})
                </option>
              ))}
            </select>
          </label>
          <label>
            Available Bed
            <select
              required
              value={form.bed_id}
              onChange={e => setForm({ ...form, bed_id: e.target.value })}
            >
              <option value="">Select available bed...</option>
              {availableBedOptions.map(bed => (
                <option key={bed.id} value={bed.id}>
                  {formatBedLabel(bed.id)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Start date
            <input required type="date" value={form.start_date} onChange={e => setForm({ ...form, start_date: e.target.value })} />
          </label>
          <label>
            End date (optional)
            <input type="date" value={form.end_date} onChange={e => setForm({ ...form, end_date: e.target.value })} />
          </label>
          <label>
            Notes
            <textarea value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} />
          </label>
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={() => setShow(false)}>Cancel</button>
            <button className="primary-button compact">Create</button>
          </div>
        </form>
      )}

      {transferringId && canManage && (
        <form className="data-form" onSubmit={submitTransfer}>
          <label>
            Destination Bed
            <select
              required
              value={transferForm.new_bed_id}
              onChange={e => setTransferForm({ ...transferForm, new_bed_id: e.target.value })}
            >
              <option value="">Select available destination bed...</option>
              {availableBedOptions.map(bed => (
                <option key={bed.id} value={bed.id}>
                  {formatBedLabel(bed.id)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Transfer reason
            <input
              required
              minLength={3}
              value={transferForm.transfer_reason}
              onChange={e => setTransferForm({ ...transferForm, transfer_reason: e.target.value })}
              placeholder="Reason for transfer"
            />
          </label>
          <label>
            Notes (optional)
            <input
              value={transferForm.notes}
              onChange={e => setTransferForm({ ...transferForm, notes: e.target.value })}
            />
          </label>
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={() => setTransferringId(null)}>Cancel</button>
            <button className="primary-button compact">Confirm transfer</button>
          </div>
        </form>
      )}

      <div className="table-card">
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Employee</th>
                <th>Bed</th>
                <th>Dates</th>
                <th>Rent</th>
                <th>Status</th>
                {canManage && <th>Actions</th>}
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr><td colSpan={canManage ? 6 : 5} className="table-state">No allocations found</td></tr>
              ) : rows.map(row => {
                const emp = employeeMap.get(row.employee_id)
                return (
                  <tr key={row.id}>
                    <td>{emp ? `${emp.employee_code} — ${emp.first_name} ${emp.last_name || ''}` : row.employee_id}</td>
                    <td>{formatBedLabel(row.bed_id)}</td>
                    <td>{row.start_date} — {row.end_date || 'Open'}</td>
                    <td>{row.monthly_rent}</td>
                    <td><span className="status-chip">{row.status?.replaceAll('_', ' ')}</span></td>
                    {canManage && (
                      <td className="row-actions">
                        {row.status === 'reserved' && (
                          <>
                            <button onClick={() => void action(row.id, 'checkIn')}>Check in</button>
                            <button onClick={() => void action(row.id, 'cancel', { reason: 'Cancelled by accommodation manager' })}>Cancel</button>
                          </>
                        )}
                        {row.status === 'active' && (
                          <>
                            <button onClick={() => void action(row.id, 'checkOut')}>Check out</button>
                            <button onClick={() => { setTransferringId(row.id); setTransferForm({ new_bed_id: '', transfer_reason: '', notes: '' }) }}>Transfer</button>
                          </>
                        )}
                      </td>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}
