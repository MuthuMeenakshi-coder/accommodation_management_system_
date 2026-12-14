import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Pencil, Plus, RefreshCw, Search, Trash2, X } from 'lucide-react'

export interface SelectOption {
  value: string
  label: string
}

export interface CrudField {
  name: string
  label: string
  type?: string
  required?: boolean
  options?: string[]
  selectOptions?: SelectOption[]
  placeholder?: string
}

interface Props {
  title: string
  eyebrow: string
  columns: { key: string; label: string; render?: (row: any) => string }[]
  fields: CrudField[]
  editFields?: CrudField[]
  load: () => Promise<any[]>
  create?: (body: any) => Promise<any>
  update?: (id: string, body: any) => Promise<any>
  remove?: (id: string) => Promise<void>
}

type Mode = 'create' | 'edit'

function parseValue(field: CrudField | undefined, value: string): any {
  if (value === '') return undefined
  if (field?.type === 'number') {
    const parsed = Number(value)
    return Number.isNaN(parsed) ? value : parsed
  }
  if (/^(true|false)$/.test(value)) return value === 'true'
  return value
}

export function CrudPage({
  title, eyebrow, columns, fields, editFields, load, create, update, remove,
}: Props) {
  const [rows, setRows] = useState<any[]>([])
  const [showForm, setShowForm] = useState(false)
  const [mode, setMode] = useState<Mode>('create')
  const [editId, setEditId] = useState<string | null>(null)
  const [values, setValues] = useState<Record<string, string>>({})
  const [searchTerm, setSearchTerm] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)

  const activeFields = mode === 'edit' && editFields ? editFields : fields

  const refresh = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setRows(await load())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load records.')
    } finally {
      setLoading(false)
    }
  }, [load])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const filteredRows = useMemo(() => {
    const q = searchTerm.trim().toLowerCase()
    if (!q) return rows
    return rows.filter(row =>
      columns.some(col => {
        const rendered = col.render ? col.render(row) : formatValue(row[col.key])
        return rendered.toLowerCase().includes(q)
      })
    )
  }, [rows, columns, searchTerm])

  const openCreate = () => {
    setMode('create')
    setEditId(null)
    setValues({})
    setError('')
    setSuccess('')
    setShowForm(true)
  }

  const openEdit = (row: any) => {
    setMode('edit')
    setEditId(row.id)
    const fieldsToFill = editFields ?? fields
    const prefilled: Record<string, string> = {}
    fieldsToFill.forEach(f => {
      if (f.type === 'password') return
      const v = row[f.name]
      if (v !== null && v !== undefined) prefilled[f.name] = String(v)
    })
    setValues(prefilled)
    setError('')
    setSuccess('')
    setShowForm(true)
  }

  const closeForm = () => {
    setShowForm(false)
    setValues({})
    setError('')
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError('')
    setSuccess('')
    setSubmitting(true)
    const fieldMap = new Map(activeFields.map(f => [f.name, f]))
    const body = Object.fromEntries(
      Object.entries(values)
        .filter(([k, v]) => fieldMap.has(k) && v !== '')
        .map(([k, v]) => [k, parseValue(fieldMap.get(k), v)])
    )
    try {
      if (mode === 'edit' && editId && update) {
        await update(editId, body)
        setSuccess('Record updated successfully.')
      } else if (mode === 'create' && create) {
        await create(body)
        setSuccess('Record created successfully.')
      }
      closeForm()
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save record.')
    } finally {
      setSubmitting(false)
    }
  }

  const deleteRow = async (id: string) => {
    if (!remove || !confirm('Are you sure you want to delete/deactivate this record?')) return
    setError('')
    setSuccess('')
    try {
      await remove(id)
      setSuccess('Record removed successfully.')
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to delete record.')
    }
  }

  const canEdit = !!update
  const canCreate = !!create
  const canDelete = !!remove

  return (
    <section className="page">
      <div className="page-heading with-actions">
        <div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1></div>
        <div className="actions">
          <div className="search-inline">
            <Search size={15} />
            <input
              type="search"
              placeholder={`Search ${title.toLowerCase()}...`}
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
            />
          </div>
          <button className="icon-button" onClick={() => void refresh()} title="Refresh"><RefreshCw size={17} /></button>
          {canCreate && (
            <button className="primary-button compact" onClick={openCreate}>
              <Plus size={17} /> New
            </button>
          )}
        </div>
      </div>

      {error && <div className="form-error page-error">{error}</div>}
      {success && <div className="form-success page-error">{success}</div>}

      {showForm && (
        <form className="data-form" onSubmit={submit}>
          {activeFields.map(field => (
            <label key={field.name}>
              {field.label}
              {field.selectOptions ? (
                <select
                  required={mode === 'create' ? field.required : false}
                  value={values[field.name] || ''}
                  onChange={e => setValues({ ...values, [field.name]: e.target.value })}
                >
                  <option value="">Select...</option>
                  {field.selectOptions.map(opt => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              ) : field.options ? (
                <select
                  required={mode === 'create' ? field.required : false}
                  value={values[field.name] || ''}
                  onChange={e => setValues({ ...values, [field.name]: e.target.value })}
                >
                  <option value="">Select...</option>
                  {field.options.map(opt => (
                    <option key={opt} value={opt}>{opt.replaceAll('_', ' ')}</option>
                  ))}
                </select>
              ) : (
                <input
                  type={field.type || 'text'}
                  step={field.type === 'number' ? 'any' : undefined}
                  required={mode === 'create' ? field.required : false}
                  placeholder={field.placeholder}
                  value={values[field.name] || ''}
                  onChange={e => setValues({ ...values, [field.name]: e.target.value })}
                />
              )}
            </label>
          ))}
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={closeForm}>
              <X size={15} /> Cancel
            </button>
            <button className="primary-button compact" type="submit" disabled={submitting}>
              {submitting ? 'Saving...' : mode === 'edit' ? 'Save changes' : 'Create'}
            </button>
          </div>
        </form>
      )}

      <div className="table-card">
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                {columns.map(col => <th key={col.key}>{col.label}</th>)}
                {(canEdit || canDelete) && <th>Actions</th>}
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={columns.length + (canEdit || canDelete ? 1 : 0)} className="table-state">Loading...</td></tr>
              ) : filteredRows.length === 0 ? (
                <tr><td colSpan={columns.length + (canEdit || canDelete ? 1 : 0)} className="table-state">No records found</td></tr>
              ) : filteredRows.map(row => (
                <tr key={row.id}>
                  {columns.map(col => (
                    <td key={col.key}>{col.render ? col.render(row) : formatValue(row[col.key])}</td>
                  ))}
                  {(canEdit || canDelete) && (
                    <td>
                      <div className="row-actions">
                        {canEdit && (
                          <button title="Edit" onClick={() => openEdit(row)}>
                            <Pencil size={14} />
                          </button>
                        )}
                        {canDelete && (
                          <button className="table-delete" title="Delete" onClick={() => void deleteRow(row.id)}>
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}

function formatValue(value: any) {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value).replaceAll('_', ' ')
}
