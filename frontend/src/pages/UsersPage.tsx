import { api } from '../api'
import { useAuth } from '../AuthContext'
import { CrudPage } from '../components/CrudPage'

export function UsersPage() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'

  return (
    <CrudPage
      title="User accounts"
      eyebrow="Administration"
      columns={[
        { key: 'email', label: 'Email' },
        { key: 'full_name', label: 'Full name' },
        { key: 'role', label: 'Role' },
        { key: 'is_active', label: 'Active' },
      ]}
      fields={[
        { name: 'email', label: 'Email', type: 'email', required: true },
        { name: 'full_name', label: 'Full name', required: true },
        { name: 'password', label: 'Password (min 12 chars)', type: 'password', required: true },
        { name: 'role', label: 'Role', options: ['accommodation_manager', 'resident'], required: true },
      ]}
      editFields={[
        { name: 'email', label: 'Email', type: 'email' },
        { name: 'full_name', label: 'Full name' },
        { name: 'role', label: 'Role', options: ['accommodation_manager', 'resident'] },
        { name: 'is_active', label: 'Active', options: ['true', 'false'] },
        { name: 'password', label: 'Reset password (optional)', type: 'password', placeholder: 'Leave blank to keep current password' },
      ]}
      load={() => api.users.list()}
      create={isAdmin ? api.users.create : undefined}
      update={isAdmin ? api.users.update : undefined}
    />
  )
}
