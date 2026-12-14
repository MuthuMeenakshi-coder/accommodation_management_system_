import { useState } from 'react'
import {
  Building2, LayoutDashboard, LogOut, Wrench, BedDouble, Users,
  Package, WalletCards, CalendarClock, BriefcaseBusiness, Sparkles,
  UserCog, CircleUser, Menu, X, QrCode, FileSpreadsheet,
} from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'
import { useAuth } from '../AuthContext'

export function AppLayout() {
  const { user, logout } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const isManagement = user?.role === 'admin' || user?.role === 'accommodation_manager'

  const closeMenu = () => setMenuOpen(false)

  return (
    <div className="app-shell">
      <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
        <div className="brand-row">
          <div className="brand"><Building2 size={22} /><span>Accommo</span></div>
          <button
            type="button"
            className="mobile-menu-close"
            onClick={closeMenu}
            aria-label="Close navigation"
          >
            <X size={20} />
          </button>
        </div>
        <nav onClick={closeMenu}>
          <NavLink to="/" end><LayoutDashboard size={18} /> Dashboard</NavLink>
          <NavLink to="/property"><Building2 size={18} /> Property</NavLink>
          <NavLink to="/allocations"><BedDouble size={18} /> {isManagement ? 'Allocations' : 'My allocations'}</NavLink>
          <NavLink to="/maintenance"><Wrench size={18} /> Maintenance</NavLink>
          <NavLink to="/inventory"><Package size={18} /> Inventory</NavLink>
          <NavLink to="/finance"><WalletCards size={18} /> {isManagement ? 'Finance' : 'My statements'}</NavLink>
          {user?.role === 'resident' && (
            <NavLink to="/room-qr"><QrCode size={18} /> My room QR</NavLink>
          )}
          {isManagement && (
            <>
              <NavLink to="/employees"><Users size={18} /> Employees</NavLink>
              <NavLink to="/ai"><Sparkles size={18} /> AI search</NavLink>
              <NavLink to="/hiring-plans"><BriefcaseBusiness size={18} /> Hiring plans</NavLink>
              <NavLink to="/forecast"><CalendarClock size={18} /> Forecast</NavLink>
            </>
          )}
          {user?.role === 'admin' && (
            <>
              <NavLink to="/bulk-import"><FileSpreadsheet size={18} /> Bulk import</NavLink>
              <NavLink to="/users"><UserCog size={18} /> Users</NavLink>
            </>
          )}
          <NavLink to="/profile"><CircleUser size={18} /> My profile</NavLink>
        </nav>
        <button className="logout-button" onClick={logout}><LogOut size={18} /> Logout</button>
      </aside>
      <main className="main-content">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-toggle"
              onClick={() => setMenuOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={20} />
            </button>
            <div><p className="eyebrow">Accommodation portal</p><strong>{user?.full_name}</strong></div>
          </div>
          <span className="role-badge">{user?.role.replaceAll('_', ' ')}</span>
        </header>
        <Outlet />
      </main>
    </div>
  )
}
