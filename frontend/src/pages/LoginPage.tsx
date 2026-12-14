import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Building2, ShieldCheck, User, Users } from 'lucide-react'
import { useAuth } from '../AuthContext'

const ROLE_CARDS = [
  {
    role: 'Admin',
    icon: ShieldCheck,
    color: '#2e73d2',
    bg: '#edf4ff',
    description: 'Primary administrator — manage managers, residents, property, and system settings.',
  },
  {
    role: 'Accommodation Manager',
    icon: Users,
    color: '#27966b',
    bg: '#e9f8f1',
    description: 'Manage daily operations — allocations, maintenance, inventory, and billing.',
  },
  {
    role: 'Resident',
    icon: User,
    color: '#d77a29',
    bg: '#fff2e5',
    description: 'View your room, room QR code, submit maintenance requests, and check monthly statements.',
  },
]

export function LoginPage() {
  const { user, login, sessionExpired, clearSessionExpired } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const redirectTo = (location.state as { from?: { pathname?: string; search?: string } } | null)?.from
  const nextPath = redirectTo?.pathname ? `${redirectTo.pathname}${redirectTo.search || ''}` : '/'
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  if (user) return <Navigate to={nextPath} replace />

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError('')
    clearSessionExpired()
    setLoading(true)
    try {
      await login(email, password)
      navigate(nextPath, { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="auth-page login-page">
      <div className="login-layout">
        <section className="login-roles">
          <div className="brand auth-brand" style={{ marginBottom: 24 }}>
            <Building2 size={28} />
            <span>Accommo</span>
          </div>
          <h2 style={{ margin: '0 0 6px', fontSize: 22 }}>Accommodation portal</h2>
          <p className="muted" style={{ marginBottom: 24 }}>
            Multi-role staff accommodation platform. Sign in with your individual account credentials.
          </p>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {ROLE_CARDS.map(({ role, icon: Icon, color, bg, description }) => (
              <div
                key={role}
                className="role-card"
                style={{ '--role-color': color, '--role-bg': bg, cursor: 'default' } as any}
              >
                <span className="role-card-icon"><Icon size={20} /></span>
                <div className="role-card-text">
                  <strong>{role}</strong>
                  <span>{description}</span>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="auth-panel login-panel">
          <p className="eyebrow">Sign in</p>
          <h1>Welcome back</h1>
          <p className="muted">Enter your email and password to access your portal.</p>

          {sessionExpired && (
            <div className="form-error" style={{ marginBottom: 16 }}>
              Your session has expired or is no longer active. Please sign in again.
            </div>
          )}

          <form onSubmit={submit}>
            <label>
              Email
              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="you@company.com"
                required
                autoComplete="email"
              />
            </label>
            <label>
              Password
              <input
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="Your password"
                required
                autoComplete="current-password"
              />
            </label>
            {error && <div className="form-error">{error}</div>}
            <button className="primary-button" disabled={loading}>
              {loading ? 'Signing in…' : 'Sign in'}
            </button>
          </form>

          <p className="auth-link">
            New resident? <Link to="/register">Create an account</Link>
          </p>
        </section>
      </div>
    </main>
  )
}
