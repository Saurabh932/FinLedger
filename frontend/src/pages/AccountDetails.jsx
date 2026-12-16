import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import AppLayout from '../components/layout/AppLayout'
import { getApiErrorMessage } from '../lib/api-error'
import { isZeroMoney } from '../lib/money'
import {
    closeAccount,
    createStatementExport,
    downloadStatementExport,
    getAccount,
    getAccountActivity,
    getStatementExport,
    getStatementExports,
    updateAccount,
} from '../services/account.service'

export default function AccountDetails() {
    const { accountId } = useParams()
    const [account, setAccount] = useState(null)
    const [activity, setActivity] = useState([])
    const [activityError, setActivityError] = useState('')
    const [activityLoading, setActivityLoading] = useState(false)
    const [page, setPage] = useState(1)
    const [totalPages, setTotalPages] = useState(1)
    const [accountName, setAccountName] = useState('')
    const [reason, setReason] = useState('')
    const [dateFrom, setDateFrom] = useState('')
    const [dateTo, setDateTo] = useState('')
    const [statementRequest, setStatementRequest] = useState(null)
    const [statementJobs, setStatementJobs] = useState([])
    const [loadedStatementAccountId, setLoadedStatementAccountId] = useState(null)
    const [activeStatementJob, setActiveStatementJob] = useState(null)
    const [statementLoading, setStatementLoading] = useState(false)
    const [statementError, setStatementError] = useState('')
    const [loading, setLoading] = useState(true)
    const [saving, setSaving] = useState(false)
    const [error, setError] = useState('')
    const [success, setSuccess] = useState('')

    useEffect(() => {
        let cancelled = false

        getAccount(accountId)
            .then((accountData) => {
                if (cancelled) return
                setAccount(accountData)
                setAccountName(accountData.account_name || '')
                setError('')
            })
            .catch((err) => {
                if (!cancelled) setError(getApiErrorMessage(err))
            })
            .finally(() => {
                if (!cancelled) setLoading(false)
            })

        return () => {
            cancelled = true
        }
    }, [accountId])

    useEffect(() => {
        let cancelled = false

        getAccountActivity(accountId, page)
            .then((activityData) => {
                if (cancelled) return
                setActivity(activityData.items || [])
                setTotalPages(activityData.total_pages || 1)
            })
            .catch((err) => {
                if (!cancelled) setActivityError(getApiErrorMessage(err))
            })
            .finally(() => {
                if (!cancelled) setActivityLoading(false)
            })

        return () => {
            cancelled = true
        }
    }, [accountId, page])

    useEffect(() => {
        let cancelled = false

        getStatementExports(accountId)
            .then((data) => {
                if (cancelled) return
                const jobs = data.items || []
                setStatementError('')
                setStatementJobs(jobs)
                setLoadedStatementAccountId(accountId)
                setActiveStatementJob(
                    jobs.find((job) =>
                        ['queued', 'processing'].includes(job.status),
                    ) || null,
                )
            })
            .catch((err) => {
                if (!cancelled) {
                    setLoadedStatementAccountId(accountId)
                    setStatementError(getApiErrorMessage(err))
                }
            })

        return () => {
            cancelled = true
        }
    }, [accountId])

    useEffect(() => {
        if (
            !activeStatementJob
            || activeStatementJob.account_id !== accountId
            || !['queued', 'processing'].includes(activeStatementJob.status)
        ) {
            return undefined
        }

        let cancelled = false
        let timer
        const poll = async () => {
            try {
                const updated = await getStatementExport(
                    accountId,
                    activeStatementJob.id,
                )
                if (cancelled) return
                setStatementError('')
                setActiveStatementJob(updated)
                setStatementJobs((jobs) => [
                    updated,
                    ...jobs.filter((job) => job.id !== updated.id),
                ])
                if (['queued', 'processing'].includes(updated.status)) {
                    timer = window.setTimeout(poll, 2000)
                }
            } catch (err) {
                if (cancelled) return
                setStatementError(getApiErrorMessage(err))
                timer = window.setTimeout(poll, 5000)
            }
        }
        timer = window.setTimeout(poll, 1500)

        return () => {
            cancelled = true
            window.clearTimeout(timer)
        }
    }, [accountId, activeStatementJob])

    const saveName = async (event) => {
        event.preventDefault()
        setSaving(true)
        setError('')
        setSuccess('')
        try {
            const updated = await updateAccount(accountId, {
                account_name: accountName.trim() || null,
            })
            setAccount(updated)
            setSuccess('Account name updated.')
        } catch (err) {
            setError(getApiErrorMessage(err))
        } finally {
            setSaving(false)
        }
    }

    const submitClosure = async (event) => {
        event.preventDefault()
        if (!account || saving || account.status !== 'active') return
        if (!isZeroMoney(account.balance)) {
            setError('The account must have a zero balance before closure.')
            return
        }
        if (!window.confirm(`Permanently close ${account.account_number}?`)) return

        setSaving(true)
        setError('')
        setSuccess('')
        try {
            const closedAccount = await closeAccount(accountId, reason)
            setAccount(closedAccount)
            setReason('')
            setSuccess('Account closed.')
        } catch (err) {
            setError(getApiErrorMessage(err))
        } finally {
            setSaving(false)
        }
    }

    const exportPdf = async () => {
        setStatementLoading(true)
        setStatementError('')
        const requestMatchesCurrentForm = (
            statementRequest
            && statementRequest.accountId === accountId
            && statementRequest.dateFrom === dateFrom
            && statementRequest.dateTo === dateTo
        )
        const requestKey = requestMatchesCurrentForm
            ? statementRequest.key
            : window.crypto.randomUUID()
        setStatementRequest({
            accountId,
            dateFrom,
            dateTo,
            key: requestKey,
        })
        try {
            const job = await createStatementExport(accountId, {
                ...(dateFrom && { date_from: dateFrom }),
                ...(dateTo && { date_to: dateTo }),
            }, requestKey)
            setStatementRequest(null)
            setActiveStatementJob(job)
            setStatementJobs((jobs) => [
                job,
                ...jobs.filter((item) => item.id !== job.id),
            ])
        } catch (err) {
            setStatementError(getApiErrorMessage(err))
        } finally {
            setStatementLoading(false)
        }

    }

    const downloadExport = async (job) => {
        setStatementError('')
        try {
            const blob = await downloadStatementExport(accountId, job.id)
            const url = URL.createObjectURL(blob)
            const anchor = document.createElement('a')
            anchor.href = url
            anchor.download = `statement-${account.account_number}.pdf`
            document.body.appendChild(anchor)
            anchor.click()
            anchor.remove()
            window.setTimeout(() => URL.revokeObjectURL(url), 1000)
        } catch (err) {
            setStatementError(getApiErrorMessage(err))
        }
    }

    const statementJobPending = statementJobs.some((job) =>
        job.account_id === accountId
        && ['queued', 'processing'].includes(job.status),
    )

    if (!account || account.id !== accountId) {
        if (loading || !error) {
            return <AppLayout><p>Loading account…</p></AppLayout>
        }
        return <AppLayout><div role="alert">{error || 'Account not found.'}</div></AppLayout>
    }

    return (
        <AppLayout>
            <div className="mx-auto max-w-5xl space-y-6">
                <Link to="/accounts" className="text-sm text-[#E85028]">← All accounts</Link>
                {error && <div role="alert" className="rounded-xl bg-red-50 p-4 text-sm text-red-700">{error}</div>}
                {success && <div role="status" className="rounded-xl bg-green-50 p-4 text-sm text-green-700">{success}</div>}

                <section className="rounded-2xl border bg-white p-6">
                    <h1 className="text-2xl font-semibold">
                        {account.account_name || account.account_type}
                    </h1>
                    <p className="mt-2 text-sm text-[#77736F]">
                        {account.account_number} · {account.account_type} · {account.currency}
                    </p>
                    <p className="mt-4 text-2xl font-semibold">
                        {account.currency} {account.balance}
                    </p>
                    <p className="mt-2 capitalize">Status: {account.status}</p>

                    {account.status === 'closed' && (
                        <div className="mt-4 rounded-xl bg-gray-50 p-4 text-sm">
                            <p>Closed: {account.closed_at ? new Date(account.closed_at).toLocaleString('en-IN') : 'Unknown'}</p>
                            <p className="mt-1">Reason: {account.closure_reason || 'Not recorded'}</p>
                        </div>
                    )}

                    {account.status === 'active' && (
                        <>
                            <form onSubmit={saveName} className="mt-6 flex flex-wrap gap-3">
                                <input
                                    aria-label="Account name"
                                    maxLength={100}
                                    value={accountName}
                                    onChange={(event) => setAccountName(event.target.value)}
                                    className="min-w-60 flex-1 rounded-xl border px-4 py-3"
                                />
                                <button disabled={saving} className="rounded-xl border px-4 py-3">
                                    Save name
                                </button>
                            </form>

                            <form onSubmit={submitClosure} className="mt-6 space-y-3 border-t pt-5">
                                <label className="block text-sm font-medium">
                                    Closure reason (5–500 characters)
                                    <textarea
                                        required
                                        minLength={5}
                                        maxLength={500}
                                        value={reason}
                                        onChange={(event) => setReason(event.target.value)}
                                        className="mt-2 w-full rounded-xl border px-4 py-3"
                                    />
                                </label>
                                <button
                                    disabled={saving || !isZeroMoney(account.balance)}
                                    className="rounded-xl bg-red-700 px-4 py-3 text-white disabled:opacity-50"
                                >
                                    {saving ? 'Processing…' : 'Permanently close account'}
                                </button>
                                {!isZeroMoney(account.balance) && (
                                    <p className="text-sm text-amber-700">
                                        Withdraw or transfer the remaining balance before closure.
                                    </p>
                                )}
                            </form>
                        </>
                    )}
                </section>

                <section className="rounded-2xl border bg-white p-6">
                    <h2 className="text-lg font-semibold">Account activity</h2>
                    {activityError && <p role="alert" className="mt-4 text-sm text-red-700">{activityError}</p>}
                    {activityLoading && <p className="mt-4 text-sm text-[#77736F]">Loading activity…</p>}
                    {activityError ? null : activity.length === 0 ? (
                        <p className="mt-4 text-sm text-[#77736F]">No activity for this account.</p>
                    ) : (
                        <div className="mt-4 divide-y">
                            {activity.map((item) => (
                                <div key={item.id} className="flex justify-between gap-4 py-3">
                                    <div>
                                        <p className="font-medium capitalize">{item.transaction_type}</p>
                                        <p className="text-xs text-[#77736F]">{item.reference}</p>
                                        <p className="text-xs text-[#77736F]">
                                            {new Date(item.created_at).toLocaleString('en-IN')}
                                        </p>
                                    </div>
                                    <span>{account.currency} {item.amount}</span>
                                </div>
                            ))}
                        </div>
                    )}
                    <div className="mt-4 flex justify-between">
                        <button
                            disabled={page <= 1 || activityLoading}
                            onClick={() => {
                                setActivityLoading(true)
                                setActivityError('')
                                setActivity([])
                                setPage((value) => value - 1)
                            }}
                        >
                            Previous
                        </button>
                        <span>Page {page} of {totalPages}</span>
                        <button
                            disabled={page >= totalPages || activityLoading}
                            onClick={() => {
                                setActivityLoading(true)
                                setActivityError('')
                                setActivity([])
                                setPage((value) => value + 1)
                            }}
                        >
                            Next
                        </button>
                    </div>
                </section>

                <section className="rounded-2xl border bg-white p-6">
                    <h2 className="text-lg font-semibold">Generate statement</h2>
                    <p className="mt-1 text-sm text-[#77736F]">
                        Statement PDFs are generated in the background and kept for seven days.
                    </p>
                    <div className="mt-4 grid gap-3 sm:grid-cols-2">
                        <label>From date<input type="date" value={dateFrom} onChange={(event) => { setStatementRequest(null); setDateFrom(event.target.value) }} className="mt-2 w-full rounded-xl border p-3" /></label>
                        <label>To date<input type="date" value={dateTo} onChange={(event) => { setStatementRequest(null); setDateTo(event.target.value) }} className="mt-2 w-full rounded-xl border p-3" /></label>
                    </div>
                    {statementError && <p role="alert" className="mt-3 text-sm text-red-700">{statementError}</p>}
                    <button disabled={statementLoading || statementJobPending || (dateFrom && dateTo && dateFrom > dateTo)} onClick={exportPdf} className="mt-4 rounded-xl bg-[#E85028] px-4 py-3 text-white disabled:opacity-50">
                        {statementLoading || statementJobPending ? 'Preparing…' : 'Generate PDF'}
                    </button>
                    <div className="mt-5 space-y-3">
                        {loadedStatementAccountId === accountId
                            && statementJobs.every((job) => job.account_id !== accountId)
                            && !statementError && (
                            <p className="text-sm text-[#77736F]">No statement exports yet.</p>
                        )}
                        {statementJobs.filter((job) => job.account_id === accountId).map((job) => (
                            <div key={job.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-gray-50 p-4">
                                <div>
                                    <p className="font-medium capitalize">{job.status}</p>
                                    <p className="text-xs text-[#77736F]">
                                        {job.date_from || 'Account opening'} – {job.date_to || 'Today'}
                                    </p>
                                    {job.failure_code && (
                                        <p role="alert" className="text-xs text-red-700">
                                            Export failed ({job.failure_code}).
                                        </p>
                                    )}
                                </div>
                                {job.status === 'completed' && (
                                    <button
                                        onClick={() => downloadExport(job)}
                                        className="rounded-xl border px-4 py-2"
                                    >
                                        Download PDF
                                    </button>
                                )}
                            </div>
                        ))}
                    </div>
                </section>
            </div>
        </AppLayout>
    )
}