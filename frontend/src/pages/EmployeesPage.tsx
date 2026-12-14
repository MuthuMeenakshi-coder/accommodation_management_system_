import { useEffect, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../AuthContext'
import { CrudPage, type CrudField, type SelectOption } from '../components/CrudPage'

export function EmployeesPage() {
  const { user } = useAuth()
  const canModify = user?.role === 'admin'
  const [userOptions, setUserOptions] = useState<SelectOption[]>([])

  useEffect(() => {
    if (!canModify) return
    api.users.list({ limit: 100 })
      .then(users => {
        setUserOptions(
          users
            .filter((u: any) => u.role !== 'admin')
            .map((u: any) => ({ value: u.id, label: `${u.full_name} (${u.email} · ${u.role})` }))
        )
      })
      .catch(() => {})
  }, [canModify])

  const commonFields: CrudField[] = [
    { name: 'first_name', label: 'First name', required: true },
    { name: 'last_name', label: 'Last name' },
    { name: 'email', label: 'Email', type: 'email', required: true },
    { name: 'phone_number', label: 'Phone' },
    { name: 'department', label: 'Department', required: true },
    { name: 'nationality', label: 'Nationality', required: true },
    { name: 'gender', label: 'Gender', required: true, options: ['male', 'female', 'other', 'prefer_not_to_say'] },
    { name: 'contract_start_date', label: 'Contract start', type: 'date', required: true },
    { name: 'contract_end_date', label: 'Contract end', type: 'date' },
    { name: 'employment_status', label: 'Status', options: ['active', 'on_leave', 'resigned', 'terminated'] },
    userOptions.length > 0
      ? { name: 'user_id', label: 'Linked user account', selectOptions: userOptions }
      : { name: 'user_id', label: 'Linked user ID (UUID)' },
  ]

  return (
    <CrudPage
      title="Employees"
      eyebrow="People management"
      columns={[
        { key: 'employee_code', label: 'Code' },
        { key: 'first_name', label: 'First name' },
        { key: 'last_name', label: 'Last name' },
        { key: 'email', label: 'Email' },
        { key: 'department', label: 'Department' },
        { key: 'gender', label: 'Gender' },
        { key: 'employment_status', label: 'Status' },
      ]}
      fields={[
        { name: 'employee_code', label: 'Employee code', required: true },
        ...commonFields,
      ]}
      editFields={commonFields}
      load={() => api.employees.list({ limit: 100 })}
      create={canModify ? api.employees.create : undefined}
      update={canModify ? api.employees.update : undefined}
      remove={canModify ? api.employees.remove : undefined}
    />
  )
}
