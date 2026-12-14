import { useEffect, useState } from 'react'
import { User, Briefcase } from 'lucide-react'
import { api } from '../api'
import { useAuth } from '../AuthContext'

export function ProfilePage() {
  const { user } = useAuth()
  const [employee, setEmployee] = useState<any | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const load = async () => {
      setLoading(true)
      setError('')
      try {
        const emp = await api.employees.me()
        setEmployee(emp)
      } catch (err: any) {
        if (err?.message?.includes('not linked') || err?.message?.includes('EMPLOYEE_PROFILE_NOT_LINKED')) {
          setEmployee(null)
        } else {
          setError(err instanceof Error ? err.message : 'Unable to load profile.')
        }
      } finally {
        setLoading(false)
      }
    }
    void load()
  }, [])

  const field = (label: string, value: any) => (
    <div className="profile-field" key={label}>
      <span className="profile-label">{label}</span>
      <span className="profile-value">{value ?? '—'}</span>
    </div>
  )

  return (
    <section className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">Account</p>
          <h1>My profile</h1>
        </div>
      </div>

      {error && <div className="form-error page-error">{error}</div>}

      <div className="table-card" style={{ marginBottom: '1.5rem', padding: '24px' }}>
        <h2 style={{ margin: '0 0 16px', fontSize: 16, display: 'flex', alignItems: 'center', gap: 8 }}>
          <User size={16} /> Account details
        </h2>
        <div className="profile-grid">
          {field('Full name', user?.full_name)}
          {field('Email', user?.email)}
          {field('Role', user?.role?.replaceAll('_', ' '))}
          {field('Account status', user?.is_active ? 'Active' : 'Inactive')}
          {field('Last login', user?.last_login_at ? new Date(user.last_login_at).toLocaleString() : 'Never')}
        </div>
      </div>

      {!loading && (
        <div className="table-card" style={{ padding: '24px' }}>
          <h2 style={{ margin: '0 0 16px', fontSize: 16, display: 'flex', alignItems: 'center', gap: 8 }}>
            <Briefcase size={16} /> Employee record
          </h2>
          {employee ? (
            <div className="profile-grid">
              {field('Employee code', employee.employee_code)}
              {field('First name', employee.first_name)}
              {field('Last name', employee.last_name)}
              {field('Department', employee.department)}
              {field('Nationality', employee.nationality)}
              {field('Gender', employee.gender?.replaceAll('_', ' '))}
              {field('Employment status', employee.employment_status?.replaceAll('_', ' '))}
              {field('Contract start', employee.contract_start_date)}
              {field('Contract end', employee.contract_end_date ?? 'Open-ended')}
              {field('Phone', employee.phone_number)}
            </div>
          ) : (
            <p className="muted" style={{ margin: 0 }}>
              Your account is not yet linked to an employee record. Contact your Accommodation Manager or Admin.
            </p>
          )}
        </div>
      )}
    </section>
  )
}
