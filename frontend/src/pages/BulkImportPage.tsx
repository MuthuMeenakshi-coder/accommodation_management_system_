import { useState } from 'react'
import { Download, FileSpreadsheet, Upload } from 'lucide-react'
import { api } from '../api'

export function BulkImportPage() {
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<any | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const downloadTemplate = async () => {
    setError('')
    try {
      await api.bulkImport.downloadTemplate()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to download Excel template.')
    }
  }

  const runImport = async (dryRun: boolean) => {
    if (!file) {
      setError('Please choose an .xlsx Excel file first.')
      return
    }
    setLoading(true)
    setError('')
    setResult(null)
    try {
      setResult(await api.bulkImport.uploadResidents(file, dryRun))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Bulk import failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="page">
      <div className="page-heading with-actions">
        <div>
          <p className="eyebrow">Onboarding</p>
          <h1>Excel bulk import</h1>
        </div>
        <button type="button" className="secondary-button" onClick={() => void downloadTemplate()}>
          <Download size={15} /> Download .xlsx template
        </button>
      </div>

      {error && <div className="form-error page-error">{error}</div>}

      <div className="table-card" style={{ padding: 20, marginBottom: '1.5rem' }}>
        <h2 style={{ margin: '0 0 8px', fontSize: 16, display: 'flex', alignItems: 'center', gap: 8 }}>
          <FileSpreadsheet size={18} /> Import employees & resident accounts (.xlsx)
        </h2>
        <p className="muted" style={{ marginBottom: 16 }}>
          Upload an Excel workbook matching the template headers. Use <strong>Validate (Dry Run)</strong> first to inspect any row errors before committing.
        </p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
          <input
            type="file"
            accept=".xlsx"
            onChange={e => setFile(e.target.files?.[0] || null)}
          />
          <button type="button" className="secondary-button" disabled={loading || !file} onClick={() => void runImport(true)}>
            Validate (Dry Run)
          </button>
          <button type="button" className="primary-button compact" disabled={loading || !file} onClick={() => void runImport(false)}>
            <Upload size={15} /> {loading ? 'Processing...' : 'Import residents'}
          </button>
        </div>
      </div>

      {result && (
        <div className="table-card" style={{ padding: 20 }}>
          <h2 style={{ margin: '0 0 12px', fontSize: 16 }}>
            {result.dry_run ? 'Validation preview' : 'Import summary'}
          </h2>
          <div className="stat-grid" style={{ marginBottom: 16 }}>
            <article className="stat-card"><div><p>Valid / Imported</p><strong>{result.imported_count}</strong></div></article>
            <article className="stat-card"><div><p>Row errors</p><strong>{result.error_count}</strong></div></article>
          </div>
          {result.errors.length > 0 && (
            <div className="table-scroll" style={{ marginBottom: 16 }}>
              <table>
                <thead><tr><th>Excel Row</th><th>Error</th></tr></thead>
                <tbody>
                  {result.errors.map((err: any) => (
                    <tr key={`${err.row}-${err.error}`}>
                      <td>Row {err.row}</td>
                      <td style={{ color: '#b42318' }}>{err.error}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {result.imported.length > 0 && (
            <div className="table-scroll">
              <table>
                <thead><tr><th>Row</th><th>Employee Code</th><th>Email</th><th>Login Created</th></tr></thead>
                <tbody>
                  {result.imported.map((item: any) => (
                    <tr key={`${item.row}-${item.employee_code}`}>
                      <td>Row {item.row}</td>
                      <td>{item.employee_code}</td>
                      <td>{item.email}</td>
                      <td>{item.resident_login_created ? 'Yes' : 'No'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
