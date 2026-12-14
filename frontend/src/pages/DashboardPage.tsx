import { useEffect, useState } from 'react'
import { BedDouble, Building2, CalendarClock, Users, Wrench, CircleUser } from 'lucide-react'
import { api } from '../api'
import { useAuth } from '../AuthContext'

export function DashboardPage() {
  const { user } = useAuth()
  const isManagement = user?.role === 'admin' || user?.role === 'accommodation_manager'

  const [overview, setOverview] = useState<any | null>(null)
  const [occupancy, setOccupancy] = useState<any | null>(null)
  const [checkouts, setCheckouts] = useState<any | null>(null)
  const [maintenance, setMaintenance] = useState<any | null>(null)
  const [myAllocs, setMyAllocs] = useState<any[]>([])
  const [myEmployee, setMyEmployee] = useState<any | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const load = async () => {
      setError('')
      if (isManagement) {
        const results = await Promise.allSettled([
          api.dashboard.overview(),
          api.dashboard.occupancy(),
          api.dashboard.upcomingCheckouts(14),
          api.dashboard.maintenance(),
        ])
        if (results[0].status === 'fulfilled') setOverview(results[0].value)
        if (results[1].status === 'fulfilled') setOccupancy(results[1].value)
        if (results[2].status === 'fulfilled') setCheckouts(results[2].value)
        if (results[3].status === 'fulfilled') setMaintenance(results[3].value)
        if (results.every(r => r.status === 'rejected')) setError('Unable to load dashboard statistics.')
      } else {
        try {
          const [allocs, maint, emp] = await Promise.all([
            api.allocations.list().catch(() => []),
            api.maintenance.list().catch(() => []),
            api.employees.me().catch(() => null),
          ])
          setMyAllocs(allocs as any[])
          setMyEmployee(emp)
          setMaintenance({
            open_requests: (maint as any[]).filter((r: any) =>
              r.status === 'open' || r.status === 'assigned' || r.status === 'in_progress'
            ).length,
          })
        } catch (err) {
          setError(err instanceof Error ? err.message : 'Unable to load your information.')
        }
      }
    }
    void load()
  }, [isManagement, user?.role])

  if (!isManagement) {
    const activeAlloc = myAllocs.find(a => a.status === 'active')
    const reservedAlloc = myAllocs.find(a => a.status === 'reserved')
    return (
      <section className="page">
        <div className="page-heading">
          <div>
            <p className="eyebrow">Resident portal</p>
            <h1>My accommodation</h1>
          </div>
        </div>
        {error && <div className="form-error page-error">{error}</div>}
        <div className="stat-grid">
          <article className="stat-card">
            <span className="stat-icon orange"><BedDouble /></span>
            <div>
              <p>Accommodation status</p>
              <strong>{activeAlloc ? 'Checked in' : reservedAlloc ? 'Reserved' : 'No allocation'}</strong>
            </div>
          </article>
          <article className="stat-card">
            <span className="stat-icon orange"><Wrench /></span>
            <div><p>Open requests</p><strong>{maintenance?.open_requests ?? '—'}</strong></div>
          </article>
          <article className="stat-card">
            <span className="stat-icon blue"><CircleUser /></span>
            <div>
              <p>My allocations</p>
              <strong>{myAllocs.length}</strong>
            </div>
          </article>
        </div>
        {myEmployee && (
          <div className="table-card" style={{ marginTop: '1.5rem', padding: '20px' }}>
            <h2 style={{ margin: '0 0 12px', fontSize: 15 }}>Employee profile summary</h2>
            <div className="profile-grid">
              <div className="profile-field"><span className="profile-label">Employee code</span><span className="profile-value">{myEmployee.employee_code}</span></div>
              <div className="profile-field"><span className="profile-label">Department</span><span className="profile-value">{myEmployee.department}</span></div>
              <div className="profile-field"><span className="profile-label">Status</span><span className="profile-value">{myEmployee.employment_status?.replaceAll('_', ' ')}</span></div>
              <div className="profile-field"><span className="profile-label">Contract end</span><span className="profile-value">{myEmployee.contract_end_date ?? 'Open-ended'}</span></div>
            </div>
          </div>
        )}
        {activeAlloc && (
          <div className="table-card" style={{ marginTop: '1.5rem', padding: '20px' }}>
            <h2 style={{ margin: '0 0 12px', fontSize: 15 }}>Current allocation</h2>
            <div className="profile-grid">
              <div className="profile-field"><span className="profile-label">Bed ID</span><span className="profile-value">{activeAlloc.bed_id}</span></div>
              <div className="profile-field"><span className="profile-label">Start date</span><span className="profile-value">{activeAlloc.start_date}</span></div>
              <div className="profile-field"><span className="profile-label">Monthly rent</span><span className="profile-value">₹{activeAlloc.monthly_rent}</span></div>
              <div className="profile-field"><span className="profile-label">Status</span><span className="profile-value">{activeAlloc.status}</span></div>
            </div>
          </div>
        )}
      </section>
    )
  }

  const cards = [
    { icon: <Building2 />, tone: 'blue', label: 'Active buildings', value: overview?.active_buildings ?? '—' },
    { icon: <Users />, tone: 'green', label: 'Active employees', value: overview?.active_employees ?? '—' },
    { icon: <BedDouble />, tone: 'orange', label: 'Available beds', value: overview ? `${overview.available_beds}/${overview.beds}` : '—' },
    { icon: <Wrench />, tone: 'orange', label: 'Open maintenance', value: maintenance?.open_requests ?? '—' },
  ]

  return (
    <section className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">{user?.role === 'admin' ? 'Administration overview' : 'Operations overview'}</p>
          <h1>{user?.role === 'admin' ? 'Admin Dashboard' : 'Manager Dashboard'}</h1>
        </div>
      </div>
      {error && <div className="form-error page-error">{error}</div>}
      <div className="stat-grid">
        {cards.map(card => (
          <article className="stat-card" key={card.label}>
            <span className={`stat-icon ${card.tone}`}>{card.icon}</span>
            <div><p>{card.label}</p><strong>{card.value}</strong></div>
          </article>
        ))}
      </div>
      {occupancy?.buildings?.length > 0 && (
        <div className="table-card" style={{ marginBottom: '1.5rem', marginTop: '1.5rem' }}>
          <h2 style={{ padding: '16px 16px 0', margin: 0, fontSize: 15 }}>Occupancy by building</h2>
          <div className="table-scroll">
            <table>
              <thead><tr><th>Building</th><th>Total beds</th><th>Occupied</th><th>Reserved</th><th>Available</th><th>Occupancy</th></tr></thead>
              <tbody>
                {occupancy.buildings.map((row: any) => (
                  <tr key={row.building_id}>
                    <td><strong>{row.building_code}</strong><div className="cell-subtitle">{row.building_name}</div></td>
                    <td>{row.total_beds}</td><td>{row.occupied_beds}</td><td>{row.reserved_beds}</td><td>{row.available_beds}</td>
                    <td><strong>{row.occupancy_percentage}%</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <div className="table-card">
        <h2 style={{ padding: '16px 16px 0', margin: 0, fontSize: 15, display: 'flex', alignItems: 'center', gap: 6 }}>
          <CalendarClock size={15} /> Upcoming check-outs (14 days)
        </h2>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Employee</th><th>Building</th><th>Room</th><th>End date</th></tr></thead>
            <tbody>
              {!checkouts || checkouts.checkouts.length === 0
                ? <tr><td colSpan={4} className="table-state">No upcoming check-outs</td></tr>
                : checkouts.checkouts.map((row: any) => (
                  <tr key={row.allocation_id}>
                    <td>{row.employee_name}</td><td>{row.building_code}</td><td>{row.room_number}</td><td>{row.end_date}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}
