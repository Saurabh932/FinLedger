
import { useCallback, useEffect, useRef, useState } from 'react'
import {
    ArrowDownLeft,
    ArrowLeftRight,
    ArrowUpRight,
    Plus,
    RefreshCw,
    Search,
    Undo2,
    X,
} from 'lucide-react'
import AppLayout from '../components/layout/AppLayout'
import { getApiErrorMessage } from '../lib/api-error'
import {
    deposit,
    createAccount,
    getAccounts,
    getTransactionDetail,
    getTransactionHistory,
    getTransactionSummary,
    reverseTransaction,
    transfer,
    withdraw,
} from '../services/transaction.service'
import { useSearchParams } from 'react-router-dom'

const initialForm = {
    account_id: '',
    source_account_id: '',
    destination_account_id: '',
    amount: '',
    description: '',
}

const currency = (value) => {
    const amount = String(value ?? '0').trim()
    const match = amount.match(/^(-?)(\d+)(?:\.(\d+))?$/)
    if (!match) return `₹${amount}`

    const [, sign, whole, fraction = ''] = match
    const formattedWhole = BigInt(whole).toLocaleString('en-IN')
    return `${sign}₹${formattedWhole}.${fraction.padEnd(2, '0').slice(0, 2)}`
}

const analyticsDateStart = (value) => `${value}T00:00:00+05:30`
const analyticsDateEnd = (value) => `${value}T23:59:59.999999+05:30`

const dateTime = (value) =>
    new Date(value).toLocaleString('en-IN', {
        dateStyle: 'medium',
        timeStyle: 'short',
    })

const inputClass =
    'mt-2 w-full rounded-xl border border-[#E5E3DF] bg-white px-4 py-3 text-sm text-[#252525] outline-none transition focus:border-[#E85028]'

const buttonClass =
    'inline-flex items-center justify-center gap-2 rounded-xl bg-[#E85028] px-5 py-3 text-sm font-medium text-white transition hover:bg-[#C94320] disabled:cursor-not-allowed disabled:opacity-50'

function SummaryCard({ label, value, icon: Icon }) {
    return (
        <div className="rounded-2xl border border-[#E5E3DF] bg-white p-5 shadow-[var(--shadow-card)]">
            <div className="flex items-center justify-between">
                <p className="text-sm text-[#77736F]">{label}</p>
                <div className="rounded-xl bg-[#FCECE7] p-3 text-[#E85028]">
                    <Icon size={19} />
                </div>
            </div>
            <p className="mt-4 text-2xl font-semibold text-[#252525]">
                {value}
            </p>
        </div>
    )
}

function TransactionModal({ transaction, onClose, onReverse, reversing }) {
    if (!transaction) return null

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
            <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
                <div className="flex items-center justify-between">
                    <h2 className="text-lg font-semibold text-[#252525]">
                        Transaction details
                    </h2>
                    <button onClick={onClose} aria-label="Close details">
                        <X size={20} />
                    </button>
                </div>

                <div className="mt-6 space-y-4">
                    <div>
                        <p className="text-xs text-[#77736F]">Amount</p>
                        <p className="mt-1 text-2xl font-semibold text-[#252525]">
                            {currency(transaction.amount)}
                        </p>
                    </div>

                    {[
                        ['Reference', transaction.reference],
                        ['Type', transaction.transaction_type],
                        ['Status', transaction.status],
                        ['Description', transaction.description || '—'],
                        ['Date', dateTime(transaction.created_at)],
                        ...(transaction.reversal_of_reference
                            ? [['Reversal of', transaction.reversal_of_reference]]
                            : []),
                        ...(transaction.reversed_by_reference
                            ? [['Reversed by', transaction.reversed_by_reference]]
                            : []),
                    ].map(([label, value]) => (
                        <div key={label} className="flex justify-between gap-4 border-b border-[#F0EEEB] pb-3">
                            <span className="text-sm text-[#77736F]">{label}</span>
                            <span className="max-w-[65%] break-all text-right text-sm font-medium text-[#252525]">
                                {value}
                            </span>
                        </div>
                    ))}

                    <div>
                        <p className="mb-3 text-sm font-semibold text-[#252525]">
                            Ledger entries
                        </p>
                        <div className="space-y-2">
                            {transaction.entries?.map((entry, index) => (
                                <div key={`${entry.account_id}-${index}`} className="flex items-center justify-between rounded-xl bg-[#F7F6F4] p-3">
                                    <div>
                                        <p className="text-sm font-medium text-[#252525]">
                                            {entry.account_number}
                                        </p>
                                        <p className="text-xs capitalize text-[#77736F]">
                                            {entry.account_type} · {entry.entry_type}
                                        </p>
                                    </div>
                                    <p className="text-sm font-semibold text-[#252525]">
                                        {currency(entry.amount)}
                                    </p>
                                </div>
                            ))}
                        </div>
                    </div>
                </div>

                {transaction.can_reverse && (
                    <p className="mt-5 rounded-xl bg-amber-50 p-3 text-xs text-amber-800">
                        Reversal posts a new immutable transaction and affects every
                        customer account in this transaction. It is rejected if it
                        would overdraw an account.
                    </p>
                )}
                <div className="mt-6 flex gap-3">
                    {transaction.can_reverse && (
                        <button
                            onClick={onReverse}
                            disabled={reversing}
                            className={`${buttonClass} flex-1`}
                        >
                            <Undo2 size={16} />
                            {reversing ? 'Reversing...' : 'Reverse transaction'}
                        </button>
                    )}
                    <button
                        onClick={onClose}
                        className={`${buttonClass} flex-1`}
                    >
                        Close
                    </button>
                </div>
            </div>
        </div>
    )
}

export default function Transactions() {
    const [searchParams] = useSearchParams()
    const [accounts, setAccounts] = useState([])
    const [form, setForm] = useState(initialForm)
    const [operation, setOperation] = useState('deposit')
    const [history, setHistory] = useState([])
    const [summary, setSummary] = useState(null)
    const [page, setPage] = useState(1)
    const [totalPages, setTotalPages] = useState(1)
    const [accountId, setAccountId] = useState(() => searchParams.get('account_id') || '')
    const [transactionType, setTransactionType] = useState(() => {
        const value = searchParams.get('transaction_type')
        return ['deposit', 'withdrawal', 'transfer', 'reversal'].includes(value) ? value : ''
    })
    const [dateFrom, setDateFrom] = useState(() => {
        const value = searchParams.get('date_from')
        return /^\d{4}-\d{2}-\d{2}$/.test(value || '') ? value : ''
    })
    const [dateTo, setDateTo] = useState(() => {
        const value = searchParams.get('date_to')
        return /^\d{4}-\d{2}-\d{2}$/.test(value || '') ? value : ''
    })
    const [search, setSearch] = useState('')
    const [selectedTransaction, setSelectedTransaction] = useState(null)
    const [loading, setLoading] = useState(true)
    const [submitting, setSubmitting] = useState(false)
    const [reversing, setReversing] = useState(false)
    const [creatingAccount, setCreatingAccount] = useState(false)
    const [showAccountForm, setShowAccountForm] = useState(false)
    const [newAccountType, setNewAccountType] = useState('savings')
    const [newAccountName, setNewAccountName] = useState('')
    const [error, setError] = useState('')
    const [success, setSuccess] = useState('')
    const idempotencyRequest = useRef(null)
    const reversalRequest = useRef(null)

    const activeAccounts = accounts.filter((account) => account.status === 'active')

    const loadAccounts = useCallback(() => getAccounts(true), [])

    const loadData = useCallback(async (requestedPage = page) => {
        const params = {
            page: requestedPage,
            page_size: 10,
            ...(accountId && { account_id: accountId }),
            ...(transactionType && { transaction_type: transactionType }),
            ...(dateFrom && { date_from: analyticsDateStart(dateFrom) }),
            ...(dateTo && { date_to: analyticsDateEnd(dateTo) }),
            ...(search.trim() && { search: search.trim() }),
        }

        return Promise.all([
            getTransactionHistory(params),
            getTransactionSummary({
                ...(accountId && { account_id: accountId }),
                ...(dateFrom && { date_from: analyticsDateStart(dateFrom) }),
                ...(dateTo && { date_to: analyticsDateEnd(dateTo) }),
            }),
        ])
    }, [accountId, page, transactionType, dateFrom, dateTo, search])

    const applyData = useCallback(([historyData, summaryData]) => {
        setHistory(historyData.items || [])
        setTotalPages(historyData.total_pages || 1)
        setSummary(summaryData)
    }, [])

    const refreshAccounts = useCallback(async () => {
        setAccounts(await loadAccounts())
    }, [loadAccounts])

    const refreshData = useCallback(async (requestedPage = page) => {
        setLoading(true)

        try {
            const historyParams = {
                page: requestedPage,
                page_size: 10,
                ...(accountId && { account_id: accountId }),
                ...(transactionType && { transaction_type: transactionType }),
                ...(dateFrom && { date_from: analyticsDateStart(dateFrom) }),
                ...(dateTo && { date_to: analyticsDateEnd(dateTo) }),
                ...(search.trim() && { search: search.trim() }),
            }
            const summaryParams = {
                ...(accountId && { account_id: accountId }),
                ...(dateFrom && { date_from: analyticsDateStart(dateFrom) }),
                ...(dateTo && { date_to: analyticsDateEnd(dateTo) }),
            }
            const [historyResult, summaryResult] = await Promise.allSettled([
                getTransactionHistory(historyParams),
                getTransactionSummary(summaryParams),
            ])
            const refreshErrors = []

            if (historyResult.status === 'fulfilled') {
                setHistory(historyResult.value.items || [])
                setTotalPages(historyResult.value.total_pages || 1)
            } else {
                refreshErrors.push(`History: ${getApiErrorMessage(historyResult.reason)}`)
            }

            if (summaryResult.status === 'fulfilled') {
                setSummary(summaryResult.value)
            } else {
                refreshErrors.push(`Summary: ${getApiErrorMessage(summaryResult.reason)}`)
            }

            return refreshErrors.length > 0 ? refreshErrors.join(' ') : null
        } finally {
            setLoading(false)
        }
    }, [accountId, dateFrom, dateTo, page, search, transactionType])

    const refreshAll = async (requestedPage = page, transactionCompleted = false) => {
        setError('')
        if (requestedPage !== page) setPage(requestedPage)

        const [accountsResult, dataResult] = await Promise.allSettled([
            refreshAccounts(),
            refreshData(requestedPage),
        ])
        const refreshErrors = []

        if (accountsResult.status === 'rejected') {
            refreshErrors.push(getApiErrorMessage(accountsResult.reason))
        }
        if (dataResult.status === 'rejected') {
            refreshErrors.push(getApiErrorMessage(dataResult.reason))
        } else if (dataResult.value) {
            refreshErrors.push(dataResult.value)
        }

        if (refreshErrors.length > 0) {
            const prefix = transactionCompleted
                ? 'Transaction completed, but some data could not be refreshed:'
                : 'Some data could not be refreshed:'
            setError(`${prefix} ${refreshErrors.join(' ')}`)
        }
    }

    useEffect(() => {
        let isActive = true

        loadAccounts()
            .then((data) => {
                if (isActive) setAccounts(data)
            })
            .catch((err) => {
                if (isActive) setError(getApiErrorMessage(err))
            })

        return () => {
            isActive = false
        }
    }, [loadAccounts])

    useEffect(() => {
        let isActive = true

        loadData()
            .then((data) => {
                if (isActive) applyData(data)
            })
            .catch((err) => {
                if (isActive) setError(getApiErrorMessage(err))
            })
            .finally(() => {
                if (isActive) setLoading(false)
            })

        return () => {
            isActive = false
        }
    }, [applyData, loadData])

    const updateForm = (event) => {
        idempotencyRequest.current = null
        setForm((current) => ({
            ...current,
            [event.target.name]: event.target.value,
        }))
    }

    const handleOperationChange = (value) => {
        idempotencyRequest.current = null
        setOperation(value)
        setForm(initialForm)
        setError('')
        setSuccess('')
    }

    const handleSubmit = async (event) => {
        event.preventDefault()
        if (submitting) return
        setError('')
        setSuccess('')

        const amount = Number(form.amount)

        if (!Number.isFinite(amount) || amount <= 0 || !/^\d+(\.\d{1,2})?$/.test(form.amount)) {
            setError('Enter a valid positive amount with up to two decimal places.')
            return
        }

        if (operation === 'transfer' && form.source_account_id === form.destination_account_id) {
            setError('Source and destination accounts must be different.')
            return
        }

        const payload = {
            amount: form.amount,
            description: form.description.trim() || null,
        }
        if (operation === 'deposit' || operation === 'withdrawal') {
            payload.account_id = form.account_id
        } else {
            payload.source_account_id = form.source_account_id
            payload.destination_account_id = form.destination_account_id
        }

        const requestFingerprint = JSON.stringify({ operation, ...payload })
        if (idempotencyRequest.current?.fingerprint !== requestFingerprint) {
            idempotencyRequest.current = {
                fingerprint: requestFingerprint,
                key: crypto.randomUUID(),
            }
        }

        setSubmitting(true)
        try {
            if (operation === 'deposit') {
                await deposit(payload, idempotencyRequest.current.key)
                setSuccess('Deposit completed successfully.')
            } else if (operation === 'withdrawal') {
                await withdraw(payload, idempotencyRequest.current.key)
                setSuccess('Withdrawal completed successfully.')
            } else {
                await transfer(payload, idempotencyRequest.current.key)
                setSuccess('Transfer completed successfully.')
            }
        } catch (err) {
            setError(getApiErrorMessage(err))
            return
        } finally {
            setSubmitting(false)
        }

        idempotencyRequest.current = null
        setForm(initialForm)

        await refreshAll(1, true)
    }

    const handleCreateAccount = async (event) => {
        event.preventDefault()
        if (creatingAccount) return
        setError('')
        setSuccess('')
        setCreatingAccount(true)

        try {
            await createAccount({
                account_type: newAccountType,
                account_name: newAccountName.trim() || null,
            })
        } catch (err) {
            setError(getApiErrorMessage(err))
            setCreatingAccount(false)
            return
        }

        setNewAccountName('')
        setShowAccountForm(false)
        setSuccess('Account created. It is now available for transactions.')
        try {
            const [accountsResult, dataResult] = await Promise.allSettled([
                refreshAccounts(),
                refreshData(),
            ])
            const refreshErrors = []
            if (accountsResult.status === 'rejected') {
                refreshErrors.push(getApiErrorMessage(accountsResult.reason))
            }
            if (dataResult.status === 'rejected') {
                refreshErrors.push(getApiErrorMessage(dataResult.reason))
            } else if (dataResult.value) {
                refreshErrors.push(dataResult.value)
            }
            if (refreshErrors.length > 0) {
                setError(`Account created, but some data could not be refreshed: ${refreshErrors.join(' ')}`)
            }
        } catch (refreshError) {
            setError(`Account created, but some data could not be refreshed: ${getApiErrorMessage(refreshError)}`)
        } finally {
            setCreatingAccount(false)
        }
    }

    const openDetails = async (id) => {
        setError('')
        try {
            const data = await getTransactionDetail(id)
            setSelectedTransaction(data)
        } catch (err) {
            setError(getApiErrorMessage(err))
        }
    }

    const handleReverse = async () => {
        if (!selectedTransaction || reversing) return

        const transaction = selectedTransaction
        const confirmed = window.confirm(
            `Reverse transaction ${transaction.reference}? This will post an immutable reversal and may affect another party's account.`,
        )
        if (!confirmed) return

        if (reversalRequest.current?.transactionId !== transaction.id) {
            reversalRequest.current = {
                transactionId: transaction.id,
                key: crypto.randomUUID(),
            }
        }

        setError('')
        setSuccess('')
        setReversing(true)
        try {
            const reversal = await reverseTransaction(
                transaction.id,
                reversalRequest.current.key,
            )
            reversalRequest.current = null
            setSuccess(`Reversal ${reversal.reference} was posted.`)
            setSelectedTransaction((current) =>
                current?.id === transaction.id
                    ? {
                        ...current,
                        can_reverse: false,
                        reversed_by_reference: reversal.reference,
                    }
                    : current,
            )
            await refreshAll(1, true)

            try {
                setSelectedTransaction(
                    await getTransactionDetail(transaction.id),
                )
            } catch (refreshError) {
                setError(
                    `Reversal completed, but transaction details could not be refreshed: ${getApiErrorMessage(refreshError)}`,
                )
            }
        } catch (err) {
            setError(getApiErrorMessage(err))
        } finally {
            setReversing(false)
        }
    }

    const accountLabel = (account) =>
        `${account.account_name || account.account_type} · ${account.account_number} · ${currency(account.balance)}`

    return (
        <AppLayout>
            <div className="mx-auto max-w-7xl space-y-7">
                <section className="flex flex-wrap items-end justify-between gap-4">
                    <div>
                        <p className="text-sm font-medium text-[#E85028]">FINANCIAL ACTIVITY</p>
                        <h1 className="mt-2 text-2xl font-semibold text-[#252525] md:text-3xl">
                            Transactions
                        </h1>
                        <p className="mt-2 text-sm text-[#77736F]">
                            Manage deposits, withdrawals, transfers and transaction history.
                        </p>
                    </div>
                    <button
                        onClick={() => refreshAll()}
                        className="inline-flex items-center gap-2 rounded-xl border border-[#E5E3DF] bg-white px-4 py-3 text-sm text-[#252525] hover:border-[#E85028]"
                    >
                        <RefreshCw size={16} /> Refresh
                    </button>
                </section>

                <section className="rounded-2xl border border-[#E5E3DF] bg-white p-5 shadow-[var(--shadow-card)]">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <h2 className="text-sm font-semibold text-[#252525]">Need another account for a transfer?</h2>
                            <p className="mt-1 text-xs text-[#77736F]">Create one here, then select it in the transfer form.</p>
                        </div>
                        <button
                            type="button"
                            onClick={() => setShowAccountForm((visible) => !visible)}
                            className="inline-flex items-center gap-2 rounded-xl border border-[#E5E3DF] px-4 py-2 text-sm text-[#252525] hover:border-[#E85028]"
                        >
                            <Plus size={16} /> {showAccountForm ? 'Cancel' : 'Add account'}
                        </button>
                    </div>

                    {showAccountForm && (
                        <form onSubmit={handleCreateAccount} className="mt-4 grid gap-3 sm:grid-cols-[1fr_2fr_auto] sm:items-end">
                            <label className="block text-sm font-medium text-[#252525]">
                                Account type
                                <select
                                    value={newAccountType}
                                    onChange={(event) => setNewAccountType(event.target.value)}
                                    className={inputClass}
                                >
                                    <option value="savings">Savings</option>
                                    <option value="current">Current</option>
                                </select>
                            </label>
                            <label className="block text-sm font-medium text-[#252525]">
                                Account name <span className="font-normal text-[#999]">(optional)</span>
                                <input
                                    value={newAccountName}
                                    onChange={(event) => setNewAccountName(event.target.value)}
                                    maxLength={100}
                                    placeholder="e.g. Savings for travel"
                                    className={inputClass}
                                />
                            </label>
                            <button type="submit" disabled={creatingAccount} className={buttonClass}>
                                {creatingAccount ? 'Creating...' : 'Create account'}
                            </button>
                        </form>
                    )}
                </section>

                {error && (
                    <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                        {error}
                    </div>
                )}
                {success && (
                    <div role="status" className="rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-700">
                        {success}
                    </div>
                )}

                <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
                    <SummaryCard label="Total transactions" value={summary?.total_transactions ?? '—'} icon={ArrowLeftRight} />
                    <SummaryCard label="Total deposits" value={currency(summary?.total_deposits)} icon={ArrowDownLeft} />
                    <SummaryCard label="Total withdrawals" value={currency(summary?.total_withdrawals)} icon={ArrowUpRight} />
                    <SummaryCard label="Total transfers" value={currency(summary?.total_transfers)} icon={RefreshCw} />
                    <SummaryCard label="Total reversals" value={currency(summary?.total_reversals)} icon={Undo2} />
                </section>

                <section className="grid gap-6 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
                    <div className="rounded-2xl border border-[#E5E3DF] bg-white p-6 shadow-[var(--shadow-card)]">
                        <div>
                            <h2 className="text-lg font-semibold text-[#252525]">New transaction</h2>
                            <p className="mt-1 text-sm text-[#77736F]">Choose an operation and enter its details.</p>
                        </div>

                        <div className="mt-5 grid grid-cols-3 gap-2 rounded-xl bg-[#F4F4F2] p-1">
                            {['deposit', 'withdrawal', 'transfer'].map((item) => (
                                <button
                                    key={item}
                                    onClick={() => handleOperationChange(item)}
                                    className={`rounded-lg px-2 py-2 text-xs font-medium capitalize transition sm:text-sm ${
                                        operation === item
                                            ? 'bg-white text-[#E85028] shadow-sm'
                                            : 'text-[#77736F] hover:text-[#252525]'
                                    }`}
                                >
                                    {item}
                                </button>
                            ))}
                        </div>

                        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
                            {operation !== 'transfer' ? (
                                <label className="block text-sm font-medium text-[#252525]">
                                    Account
                                    <select
                                        name="account_id"
                                        value={form.account_id}
                                        onChange={updateForm}
                                        required
                                        className={inputClass}
                                    >
                                        <option value="">Select account</option>
                                        {activeAccounts.map((account) => (
                                            <option key={account.id} value={account.id}>
                                                {accountLabel(account)}
                                            </option>
                                        ))}
                                    </select>
                                </label>
                            ) : (
                                <>
                                    <label className="block text-sm font-medium text-[#252525]">
                                        From account
                                        <select
                                            name="source_account_id"
                                            value={form.source_account_id}
                                            onChange={updateForm}
                                            required
                                            className={inputClass}
                                        >
                                            <option value="">Select source account</option>
                                            {activeAccounts.map((account) => (
                                                <option key={account.id} value={account.id}>
                                                    {accountLabel(account)}
                                                </option>
                                            ))}
                                        </select>
                                    </label>
                                    <label className="block text-sm font-medium text-[#252525]">
                                        To account
                                        <select
                                            name="destination_account_id"
                                            value={form.destination_account_id}
                                            onChange={updateForm}
                                            required
                                            className={inputClass}
                                        >
                                            <option value="">Select destination account</option>
                                            {activeAccounts
                                                .filter((account) => account.id !== form.source_account_id)
                                                .map((account) => (
                                                    <option key={account.id} value={account.id}>
                                                        {accountLabel(account)}
                                                    </option>
                                                ))}
                                        </select>
                                    </label>
                                </>
                            )}

                            <label className="block text-sm font-medium text-[#252525]">
                                Amount (INR)
                                <input
                                    name="amount"
                                    type="number"
                                    min="0.01"
                                    step="0.01"
                                    value={form.amount}
                                    onChange={updateForm}
                                    placeholder="0.00"
                                    required
                                    className={inputClass}
                                />
                            </label>

                            <label className="block text-sm font-medium text-[#252525]">
                                Description <span className="font-normal text-[#999]">(optional)</span>
                                <input
                                    name="description"
                                    value={form.description}
                                    onChange={updateForm}
                                    maxLength={255}
                                    placeholder="Add a note"
                                    className={inputClass}
                                />
                            </label>

                            <button type="submit" disabled={submitting || activeAccounts.length === 0} className={`${buttonClass} w-full`}>
                                {submitting ? 'Processing...' : `Confirm ${operation}`}
                            </button>

                            {activeAccounts.length === 0 && (
                                <p className="text-xs text-amber-700">
                                    You need an active account before creating a transaction.
                                </p>
                            )}
                        </form>
                    </div>

                    <div className="rounded-2xl border border-[#E5E3DF] bg-white p-6 shadow-[var(--shadow-card)]">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                            <div>
                                <h2 className="text-lg font-semibold text-[#252525]">Transaction history</h2>
                                <p className="mt-1 text-sm text-[#77736F]">Review and inspect your recent activity.</p>
                            </div>
                            <span className="rounded-lg bg-[#F4F4F2] px-3 py-2 text-xs text-[#77736F]">
                                {history.length} shown
                            </span>
                        </div>

                        <div className="mt-5 grid gap-3 sm:grid-cols-2">
                            <div className="relative sm:col-span-2">
                                <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#999]" />
                                <input
                                    value={search}
                                    onChange={(event) => {
                                        setLoading(true)
                                        setError('')
                                        setSearch(event.target.value)
                                        setPage(1)
                                    }}
                                    placeholder="Search reference or description"
                                    className={`${inputClass} mt-0 pl-9`}
                                />
                            </div>
                            <select
                                aria-label="Filter by account"
                                value={accountId}
                                onChange={(event) => {
                                    setLoading(true)
                                    setError('')
                                    setAccountId(event.target.value)
                                    setPage(1)
                                }}
                                className={inputClass}
                            >
                                <option value="">All accounts</option>
                                {accounts.map((account) => (
                                    <option key={account.id} value={account.id}>
                                        {account.account_name || account.account_type} · {account.account_number}
                                    </option>
                                ))}
                            </select>
                            <select
                                value={transactionType}
                                onChange={(event) => {
                                    setLoading(true)
                                    setError('')
                                    setTransactionType(event.target.value)
                                    setPage(1)
                                }}
                                className={inputClass}
                            >
                                <option value="">All transaction types</option>
                                <option value="deposit">Deposits</option>
                                <option value="withdrawal">Withdrawals</option>
                                <option value="transfer">Transfers</option>
                                <option value="reversal">Reversals</option>
                            </select>
                            <input
                                type="date"
                                aria-label="From date"
                                value={dateFrom}
                                onChange={(event) => {
                                    setLoading(true)
                                    setError('')
                                    setDateFrom(event.target.value)
                                    setPage(1)
                                }}
                                className={inputClass}
                            />
                            <input
                                type="date"
                                aria-label="To date"
                                value={dateTo}
                                onChange={(event) => {
                                    setLoading(true)
                                    setError('')
                                    setDateTo(event.target.value)
                                    setPage(1)
                                }}
                                className={`${inputClass} sm:col-span-2`}
                            />
                        </div>

                        <div className="mt-5">
                            {loading ? (
                                <p className="py-10 text-center text-sm text-[#77736F]">Loading transactions...</p>
                            ) : history.length === 0 ? (
                                <div className="py-10 text-center">
                                    <ArrowLeftRight className="mx-auto text-[#B8B4AE]" size={28} />
                                    <p className="mt-3 text-sm font-medium text-[#252525]">No transactions found</p>
                                    <p className="mt-1 text-xs text-[#77736F]">Your transactions will appear here.</p>
                                </div>
                            ) : (
                                <div className="divide-y divide-[#F0EEEB]">
                                    {history.map((item) => (
                                        <button
                                            key={item.id}
                                            onClick={() => openDetails(item.id)}
                                            className="flex w-full items-center justify-between gap-3 py-4 text-left transition hover:bg-[#FAF9F7]"
                                        >
                                            <div className="flex min-w-0 items-center gap-3">
                                                <div className="rounded-xl bg-[#FCECE7] p-3 text-[#E85028]">
                                                    {item.transaction_type === 'deposit'
                                                        ? <ArrowDownLeft size={17} />
                                                        : item.transaction_type === 'withdrawal'
                                                            ? <ArrowUpRight size={17} />
                                                            : item.transaction_type === 'reversal'
                                                                ? <Undo2 size={17} />
                                                                : <ArrowLeftRight size={17} />}
                                                </div>
                                                <div className="min-w-0">
                                                    <p className="truncate text-sm font-medium capitalize text-[#252525]">
                                                        {item.transaction_type}
                                                    </p>
                                                    <p className="mt-1 truncate text-xs text-[#77736F]">
                                                        {item.reference}
                                                    </p>
                                                    <p className="mt-1 text-xs text-[#999]">
                                                        {dateTime(item.created_at)}
                                                    </p>
                                                </div>
                                            </div>
                                            <div className="shrink-0 text-right">
                                                <p className="text-sm font-semibold text-[#252525]">
                                                    {currency(item.amount)}
                                                </p>
                                                <p className="mt-1 text-xs capitalize text-[#398365]">
                                                    {item.status}
                                                </p>
                                            </div>
                                        </button>
                                    ))}
                                </div>
                            )}
                        </div>

                        <div className="mt-4 flex items-center justify-between border-t border-[#F0EEEB] pt-4">
                            <p className="text-xs text-[#77736F]">Page {page} of {totalPages}</p>
                            <div className="flex gap-2">
                                <button
                                    disabled={page <= 1 || loading}
                                    onClick={() => {
                                        setLoading(true)
                                        setError('')
                                        setPage((current) => current - 1)
                                    }}
                                    className="rounded-lg border border-[#E5E3DF] px-3 py-2 text-xs disabled:opacity-40"
                                >
                                    Previous
                                </button>
                                <button
                                    disabled={page >= totalPages || loading}
                                    onClick={() => {
                                        setLoading(true)
                                        setError('')
                                        setPage((current) => current + 1)
                                    }}
                                    className="rounded-lg border border-[#E5E3DF] px-3 py-2 text-xs disabled:opacity-40"
                                >
                                    Next
                                </button>
                            </div>
                        </div>
                    </div>
                </section>
            </div>

            <TransactionModal
                transaction={selectedTransaction}
                onClose={() => setSelectedTransaction(null)}
                onReverse={handleReverse}
                reversing={reversing}
            />
        </AppLayout>
    )
}
