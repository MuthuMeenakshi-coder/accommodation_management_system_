import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { api, listAll } from '../api'
import { useAuth } from '../AuthContext'

export function FinancePage() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const canManage = user?.role === 'admin' || user?.role === 'accommodation_manager'

  const [rows, setRows] = useState<any[]>([])
  const [allocations, setAllocations] = useState<any[]>([])
  const [employees, setEmployees] = useState<any[]>([])
  const [statusFilter, setStatusFilter] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [show, setShow] = useState(false)
  const [form, setForm] = useState({
    allocation_id: '',
    employee_id: '',
    billing_period_start: '',
    billing_period_end: '',
    monthly_rent: '',
  })

  const refresh = useCallback(async () => {
    try {
      setRows(await api.finance.statements({ status: statusFilter || undefined, limit: 100 }))
      setError('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load statements')
    }
  }, [statusFilter])

  useEffect(() => {
    void refresh()
  }, [refresh])

  useEffect(() => {
    if (canManage) {
      Promise.all([
        listAll(api.allocations.list).catch(() => []),
        listAll(api.employees.list).catch(() => []),
      ]).then(([a, e]) => {
        setAllocations(a)
        setEmployees(e)
      })
    } else {
      api.employees.me()
        .then(me => setEmployees(me ? [me] : []))
        .catch(() => setEmployees([]))
    }
  }, [canManage])

  const employeeMap = useMemo(() => new Map(employees.map(e => [e.id, e])), [employees])
  const billableAllocations = allocations.filter(a => a.status === 'active' || a.status === 'checked_out' || a.status === 'transferred')

  const selectAllocation = (allocId: string) => {
    const alloc = allocations.find(a => a.id === allocId)
    if (alloc) {
      setForm({
        ...form,
        allocation_id: alloc.id,
        employee_id: alloc.employee_id,
        monthly_rent: String(alloc.monthly_rent),
      })
    } else {
      setForm({ ...form, allocation_id: allocId })
    }
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setSuccess('')
    try {
      await api.finance.createStatement({ ...form, monthly_rent: Number(form.monthly_rent) })
      setShow(false)
      setForm({ allocation_id: '', employee_id: '', billing_period_start: '', billing_period_end: '', monthly_rent: '' })
      setSuccess('Rent statement created.')
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create statement')
    }
  }

  const action = async (id: string, name: 'generate' | 'pay' | 'cancel') => {
    setError('')
    setSuccess('')
    try {
      await api.finance[name](id)
      setSuccess(`Statement ${name === 'pay' ? 'marked as paid' : `${name}d`}.`)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed')
    }
  }

  return (
    <section className="page">
      <div className="page-heading with-actions">
        <div>
          <p className="eyebrow">{canManage ? 'Accommodation billing' : 'Monthly deductions'}</p>
          <h1>{canManage ? 'Finance' : 'My statements'}</h1>
        </div>
        <div className="actions">
          <select
            className="filter-select"
            value={statusFilter}
            onChange={e => setStatusFilter(e.target.value)}
            aria-label="Filter statements by status"
          >
            <option value="">All statuses</option>
            <option value="draft">Draft</option>
            <option value="generated">Generated</option>
            <option value="paid">Paid</option>
            <option value="cancelled">Cancelled</option>
          </select>
          {canManage && <button className="primary-button compact" onClick={() => setShow(true)}>New statement</button>}
        </div>
      </div>

      {error && <div className="form-error page-error">{error}</div>}
      {success && <div className="form-success page-error">{success}</div>}

      {show && canManage && (
        <form className="data-form" onSubmit={submit}>
          <label>
            Allocation
            <select required value={form.allocation_id} onChange={e => selectAllocation(e.target.value)}>
              <option value="">Select checked-in allocation...</option>
              {billableAllocations.map(a => {
                const emp = employeeMap.get(a.employee_id)
                return (
                  <option key={a.id} value={a.id}>
                    {emp ? `${emp.employee_code} (${emp.first_name})` : a.employee_id.slice(0, 8)} · {a.start_date} · ₹{a.monthly_rent} ({a.status})
                  </option>
                )
              })}
            </select>
          </label>
          <label>Period start<input required type="date" value={form.billing_period_start} onChange={e => setForm({ ...form, billing_period_start: e.target.value })} /></label>
          <label>Period end<input required type="date" value={form.billing_period_end} onChange={e => setForm({ ...form, billing_period_end: e.target.value })} /></label>
          <label>Monthly rent<input required type="number" step="any" value={form.monthly_rent} onChange={e => setForm({ ...form, monthly_rent: e.target.value })} /></label>
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={() => setShow(false)}>Cancel</button>
            <button className="primary-button compact">Create</button>
          </div>
        </form>
      )}

      <div className="table-card">
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Period</th><th>Employee</th><th>Charged days</th><th>Amount</th><th>Status</th>
                {canManage && <th>Actions</th>}
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr><td colSpan={canManage ? 6 : 5} className="table-state">No rent statements found</td></tr>
              ) : rows.map(row => {
                const emp = employeeMap.get(row.employee_id)
                return (
                  <tr key={row.id}>
                    <td>{row.billing_period_start} — {row.billing_period_end}</td>
                    <td>{emp ? `${emp.employee_code} — ${emp.first_name} ${emp.last_name || ''}` : row.employee_id}</td>
                    <td>{row.charged_days}/{row.total_days}</td>
                    <td>₹{row.amount_due}</td>
                    <td><span className="status-chip">{row.status}</span></td>
                    {canManage && (
                      <td className="row-actions">
                        {row.status === 'draft' && <button onClick={() => void action(row.id, 'generate')}>Generate</button>}
                        {row.status === 'generated' && isAdmin && <button onClick={() => void action(row.id, 'pay')}>Mark paid</button>}
                        {['draft', 'generated'].includes(row.status) && isAdmin && <button onClick={() => void action(row.id, 'cancel')}>Cancel</button>}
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
