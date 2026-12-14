import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider, useAuth } from './AuthContext'
import { AppLayout } from './components/AppLayout'
import { DashboardPage } from './pages/DashboardPage'
import { LoginPage } from './pages/LoginPage'
import { MaintenancePage } from './pages/MaintenancePage'
import { RegisterPage } from './pages/RegisterPage'
import { PropertyPage } from './pages/PropertyPage'
import { EmployeesPage } from './pages/EmployeesPage'
import { AllocationsPage } from './pages/AllocationsPage'
import { InventoryPage } from './pages/InventoryPage'
import { FinancePage } from './pages/FinancePage'
import { HiringPlansPage } from './pages/HiringPlansPage'
import { ForecastPage } from './pages/ForecastPage'
import { UsersPage } from './pages/UsersPage'
import { AiPage } from './pages/AiPage'
import { ProfilePage } from './pages/ProfilePage'
import { RoomQrPage } from './pages/RoomQrPage'
import { QuickMaintenancePage } from './pages/QuickMaintenancePage'
import { BulkImportPage } from './pages/BulkImportPage'
import './App.css'

function ProtectedRoutes() {
  const { user } = useAuth()
  const location = useLocation()
  return user ? <Outlet /> : <Navigate to="/login" replace state={{ from: location }} />
}

function ManagementRoutes() {
  const { user } = useAuth()
  const allowed = user?.role === 'admin' || user?.role === 'accommodation_manager'
  return allowed ? <Outlet /> : <Navigate to="/" replace />
}

function QrRoutes() {
  const { user } = useAuth()
  return user?.role === 'resident' ? <Outlet /> : <Navigate to="/" replace />
}

function AdminRoutes() {
  const { user } = useAuth()
  return user?.role === 'admin' ? <Outlet /> : <Navigate to="/" replace />
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<ProtectedRoutes />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="/property" element={<PropertyPage />} />
          <Route path="/allocations" element={<AllocationsPage />} />
          <Route path="/maintenance" element={<MaintenancePage />} />
          <Route path="/quick-maintenance/:roomId" element={<QuickMaintenancePage />} />
          <Route path="/inventory" element={<InventoryPage />} />
          <Route path="/finance" element={<FinancePage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route element={<QrRoutes />}>
            <Route path="/room-qr" element={<RoomQrPage />} />
          </Route>
          <Route element={<ManagementRoutes />}>
            <Route path="/employees" element={<EmployeesPage />} />
            <Route path="/hiring-plans" element={<HiringPlansPage />} />
            <Route path="/forecast" element={<ForecastPage />} />
            <Route path="/ai" element={<AiPage />} />
          </Route>
          <Route element={<AdminRoutes />}>
            <Route path="/users" element={<UsersPage />} />
            <Route path="/bulk-import" element={<BulkImportPage />} />
          </Route>
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider><AppRoutes /></AuthProvider>
    </BrowserRouter>
  )
}

export default App
