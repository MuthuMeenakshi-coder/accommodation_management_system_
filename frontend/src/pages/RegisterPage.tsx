import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { Building2 } from 'lucide-react'
import { useAuth } from '../AuthContext'

export function RegisterPage() {
  const { user, register } = useAuth()
  const navigate = useNavigate()
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [employeeCode, setEmployeeCode] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  if (user) return <Navigate to="/" replace />


  return (
    <main className="auth-page"><section className="auth-panel">
      <div className="brand auth-brand"><Building2 size={28} /><span>Accommo</span></div>
      <p className="eyebrow">New resident account</p><h1>Create account</h1>
      <p className="muted">Register to view accommodation and submit requests.</p>
      <form onSubmit={async (event) => { event.preventDefault(); setError(''); setLoading(true); try { await register(email, password, fullName, employeeCode || undefined); navigate('/') } catch (err) { setError(err instanceof Error ? err.message : 'Registration failed.') } finally { setLoading(false) } }}>
        <label>Full name<input value={fullName} onChange={(e) => setFullName(e.target.value)} minLength={2} required /></label>
        <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={12} required /></label>
        <label>Employee code (links your accommodation record)<input value={employeeCode} onChange={(e) => setEmployeeCode(e.target.value)} placeholder="e.g. EMP-0001" /></label>
        {error && <div className="form-error">{error}</div>}
        <button className="primary-button" disabled={loading}>{loading ? 'Creating...' : 'Create account'}</button>
      </form>
      <p className="auth-link">Already registered? <Link to="/login">Sign in</Link></p>
    </section></main>
  )
}
