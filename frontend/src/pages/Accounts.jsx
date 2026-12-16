import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Wallet } from 'lucide-react'
import AppLayout from '../components/layout/AppLayout'
import { getApiErrorMessage } from '../lib/api-error'
import { formatMoney } from '../lib/money'
import { createAccount, getAccounts } from '../services/account.service'

const inputClass =
    'mt-2 w-full rounded-xl border border-[#E5E3DF] bg-white px-4 py-3 text-sm outline-none focus:border-[#E85028]'

export default function Accounts() {
    const [accounts, setAccounts] = useState([])
    const [includeClosed, setIncludeClosed] = useState(false)
    const [loading, setLoading] = useState(true)
    const [saving, setSaving] = useState(false)
    const [accountType, setAccountType] = useState('savings')
    const [accountName, setAccountName] = useState('')
    const [error, setError] = useState('')
    const [loadError, setLoadError] = useState('')
    const [success, setSuccess] = useState('')

    useEffect(() => {
        let cancelled = false

        getAccounts(includeClosed)
            .then((data) => {
                if (!cancelled) {
                    setAccounts(data)
                    setLoadError('')
                }
            })
            .catch((err) => {
                if (!cancelled) setLoadError(getApiErrorMessage(err))
            })
            .finally(() => {
                if (!cancelled) setLoading(false)
            })

        return () => {
            cancelled = true
        }
    }, [includeClosed])

    const submit = async (event) => {
        event.preventDefault()
        if (saving) return
        setSaving(true)
        setError('')
        setSuccess('')
        try {
            const createdAccount = await createAccount({
                account_type: accountType,
                account_name: accountName.trim() || null,
            })
            setAccounts((current) => [createdAccount, ...current])
            setAccountName('')
            setSuccess('Account created.')
        } catch (err) {
            setError(getApiErrorMessage(err))
        } finally {
            setSaving(false)
        }
    }

    return (
        <AppLayout>
            <div className="mx-auto max-w-7xl space-y-6">
                <header>
                    <p className="text-sm font-medium text-[#E85028]">ACCOUNT MANAGEMENT</p>
                    <h1 className="mt-2 text-3xl font-semibold text-[#252525]">Your accounts</h1>
                    <p className="mt-2 text-sm text-[#77736F]">
                        Create, review, rename, and safely close your accounts.
                    </p>
                </header>

                {error && <div role="alert" className="rounded-xl bg-red-50 p-4 text-sm text-red-700">{error}</div>}
                {loadError && <div role="alert" className="rounded-xl bg-red-50 p-4 text-sm text-red-700">{loadError}</div>}
                {success && <div role="status" className="rounded-xl bg-green-50 p-4 text-sm text-green-700">{success}</div>}

                <form onSubmit={submit} className="grid gap-3 rounded-2xl border bg-white p-5 sm:grid-cols-3">
                    <label className="text-sm font-medium">
                        Type
                        <select value={accountType} onChange={(event) => setAccountType(event.target.value)} className={inputClass}>
                            <option value="savings">Savings</option>
                            <option value="current">Current</option>
                        </select>
                    </label>
                    <label className="text-sm font-medium">
                        Account name (optional)
                        <input value={accountName} maxLength={100} onChange={(event) => setAccountName(event.target.value)} className={inputClass} />
                    </label>
                    <button disabled={saving} className="mt-6 inline-flex items-center justify-center gap-2 rounded-xl bg-[#E85028] px-4 py-3 text-sm text-white disabled:opacity-50">
                        <Plus size={16} /> {saving ? 'Creating…' : 'Create account'}
                    </button>
                </form>

                <label className="flex items-center gap-2 text-sm text-[#555]">
                    <input
                        type="checkbox"
                        checked={includeClosed}
                        onChange={(event) => {
                            setLoading(true)
                            setLoadError('')
                            setIncludeClosed(event.target.checked)
                        }}
                    />
                    Include closed accounts
                </label>

                {loading ? (
                    <p>Loading accounts…</p>
                ) : loadError ? null : accounts.length === 0 ? (
                    <p className="rounded-xl bg-white p-8 text-center text-sm text-[#77736F]">
                        No accounts found. Create an account to get started.
                    </p>
                ) : (
                    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                        {accounts.map((account) => (
                            <Link key={account.id} to={`/accounts/${account.id}`} className="rounded-2xl border bg-white p-5 hover:border-[#E85028]">
                                <div className="flex items-center justify-between">
                                    <Wallet className="text-[#E85028]" />
                                    <span className={`text-xs capitalize ${account.status === 'active' ? 'text-green-700' : 'text-gray-500'}`}>
                                        {account.status}
                                    </span>
                                </div>
                                <h2 className="mt-4 font-semibold text-[#252525]">
                                    {account.account_name || account.account_type}
                                </h2>
                                <p className="mt-1 text-sm text-[#77736F]">
                                    {account.account_number} · {account.account_type}
                                </p>
                                <p className="mt-3 text-xl font-semibold">{formatMoney(account.balance)}</p>
                                <p className="text-xs text-[#77736F]">{account.currency}</p>
                            </Link>
                        ))}
                    </div>
                )}
            </div>
        </AppLayout>
    )
}