import { useEffect, useRef, useState } from 'react'
import { Bot, LoaderCircle, Send, ShieldCheck } from 'lucide-react'
import AppLayout from '../components/layout/AppLayout'
import { getApiErrorMessage } from '../lib/api-error'
import {
    buildAssistantMessages,
    buildDeterministicAssistantAnswer,
    MAX_ASSISTANT_QUESTION_LENGTH,
} from '../lib/assistant'
import {
    formatAnalyticsCurrency,
    getDefaultAnalyticsRange,
} from '../lib/analytics'
import { getAccounts } from '../services/account.service'
import {
    generateLocalAssistantAnswer,
    getLocalAssistantModelState,
    preloadLocalAssistantModel,
    subscribeToLocalAssistantModel,
} from '../services/assistant-model'
import { getAnalyticsOverview } from '../services/analytics.service'

const inputClass =
    'mt-2 w-full rounded-xl border border-[#E5E3DF] bg-white px-4 py-3 text-sm text-[#252525] outline-none focus:border-[#E85028]'

const suggestions = [
    'Summarize my activity for this period.',
    'Compare money out with the previous period.',
    'How much did I transfer?',
]

const preparationTips = [
    'Your exact totals always appear separately as verified figures, so you can distinguish facts from the AI summary.',
    'Choose an account and date range to focus the summary on the activity you want to review.',
    'The assistant is read-only: it cannot move money, edit an account, or reverse a transaction.',
    'Only aggregate totals and transaction-type counts are used for the summary; transaction descriptions and references stay out of the prompt.',
]

function PreparationTips() {
    const [activeTip, setActiveTip] = useState(0)

    useEffect(() => {
        const interval = window.setInterval(() => {
            setActiveTip((current) => (current + 1) % preparationTips.length)
        }, 5500)
        return () => window.clearInterval(interval)
    }, [])

    return (
        <div className="overflow-hidden rounded-2xl border border-[#E5E3DF] bg-white shadow-[var(--shadow-card)]">
            <div
                className="flex transition-transform duration-700 ease-out motion-reduce:transition-none"
                style={{ transform: `translateX(-${activeTip * 100}%)` }}
            >
                {preparationTips.map((tip) => (
                    <div key={tip} className="w-full shrink-0 p-5 text-left md:p-6">
                        <p className="text-xs font-semibold tracking-wide text-[#E85028]">
                            WHILE YOU WAIT
                        </p>
                        <p className="mt-3 text-sm leading-6 text-[#393632]">{tip}</p>
                    </div>
                ))}
            </div>
            <div className="flex justify-center gap-2 pb-5" aria-label="Assistant preparation tips">
                {preparationTips.map((tip, index) => (
                    <button
                        key={tip}
                        type="button"
                        aria-label={`Show tip ${index + 1}`}
                        aria-current={index === activeTip}
                        onClick={() => setActiveTip(index)}
                        className={`h-2 rounded-full transition-all ${
                            index === activeTip
                                ? 'w-6 bg-[#E85028]'
                                : 'w-2 bg-[#D6D2CC]'
                        }`}
                    />
                ))}
            </div>
        </div>
    )
}

function AssistantPreparation({ message }) {
    return (
        <AppLayout>
            <div className="mx-auto flex max-w-2xl flex-col justify-center space-y-6 py-10 md:min-h-[70vh]">
                <section className="rounded-2xl border border-[#D7E9DE] bg-[#F1F8F3] p-6 text-center shadow-[var(--shadow-card)] md:p-8">
                    <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-[#E85028]">
                        <LoaderCircle className="animate-spin" size={24} />
                    </span>
                    <h1 className="mt-5 text-xl font-semibold text-[#252525]">
                        Preparing your local assistant
                    </h1>
                    <p role="status" className="mt-2 text-sm leading-6 text-[#315D42]">
                        {message}
                    </p>
                    <p className="mt-3 text-xs leading-5 text-[#51705B]">
                        Keep this tab open. The download happens in the background and is cached by your browser for future visits.
                    </p>
                </section>
                <PreparationTips />
            </div>
        </AppLayout>
    )
}

function Assistant() {
    const [accounts, setAccounts] = useState([])
    const [accountsError, setAccountsError] = useState('')
    const [filters, setFilters] = useState(getDefaultAnalyticsRange)
    const [accountId, setAccountId] = useState('')
    const [question, setQuestion] = useState('')
    const [overview, setOverview] = useState(null)
    const [answer, setAnswer] = useState('')
    const [error, setError] = useState('')
    const [warning, setWarning] = useState('')
    const [status, setStatus] = useState('')
    const [working, setWorking] = useState(false)
    const [modelState, setModelState] = useState(getLocalAssistantModelState)
    const answerRef = useRef(null)

    useEffect(() => {
        const unsubscribe = subscribeToLocalAssistantModel(setModelState)
        preloadLocalAssistantModel().catch(() => {})
        return unsubscribe
    }, [])

    useEffect(() => {
        if (answer && overview) {
            answerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
        }
    }, [answer, overview])

    useEffect(() => {
        let active = true
        getAccounts(true)
            .then((data) => {
                if (active) setAccounts(data)
            })
            .catch((requestError) => {
                if (active) setAccountsError(getApiErrorMessage(requestError))
            })

        return () => {
            active = false
        }
    }, [])

    const updateFilter = (event) => {
        const { name, value } = event.target
        setFilters((current) => ({ ...current, [name]: value }))
    }

    const askAssistant = async (event) => {
        event.preventDefault()
        const trimmedQuestion = question.trim()
        if (!trimmedQuestion) {
            setError('Enter a question to continue.')
            return
        }
        if (filters.date_from > filters.date_to) {
            setError('The start date must be on or before the end date.')
            return
        }

        setWorking(true)
        setError('')
        setWarning('')
        setAnswer('')
        setOverview(null)
        setStatus('Loading your authorized analytics summary...')

        try {
            const data = await getAnalyticsOverview({
                date_from: filters.date_from,
                date_to: filters.date_to,
                interval: 'month',
                ...(accountId && { account_id: accountId }),
            })
            setOverview(data)

            try {
                const messages = buildAssistantMessages(trimmedQuestion, data)
                setStatus('Preparing the local Hugging Face model...')
                const generatedAnswer = await generateLocalAssistantAnswer(
                    messages,
                    setStatus,
                )
                setAnswer(generatedAnswer)
            } catch (modelError) {
                setAnswer(buildDeterministicAssistantAnswer(data))
                setWarning(
                    `Local AI is unavailable (${modelError.message}). This answer uses a verified summary.`,
                )
            }
        } catch (requestError) {
            setError(getApiErrorMessage(requestError))
            setStatus('')
        } finally {
            setWorking(false)
        }
    }

    if (modelState.status === 'idle' || modelState.status === 'loading') {
        return <AssistantPreparation message={modelState.message} />
    }

    return (
        <AppLayout>
            <div className="mx-auto max-w-5xl space-y-7">
                <header>
                    <p className="text-sm font-medium text-[#E85028]">
                        FEATURE 9 · PRIVATE, READ-ONLY
                    </p>
                    <h1 className="mt-2 text-2xl font-semibold text-[#252525] md:text-3xl">
                        AI Financial Assistant
                    </h1>
                    <p className="mt-2 text-sm text-[#77736F]">
                        Ask for a plain-language summary of your posted activity.
                        Financial figures come from your authorized analytics.
                    </p>
                </header>

                <div className="flex gap-3 rounded-2xl border border-[#D7E9DE] bg-[#F1F8F3] p-4 text-sm text-[#315D42]">
                    <ShieldCheck className="mt-0.5 shrink-0" size={18} />
                    <p>
                        The compact SmolLM2 model runs in this browser. Model
                        files are downloaded from Hugging Face on first use;
                        your question and financial data are not sent to an AI
                        provider. The assistant is read-only and is not
                        financial advice.
                    </p>
                </div>

                <form
                    onSubmit={askAssistant}
                    className="space-y-5 rounded-2xl border border-[#E5E3DF] bg-white p-5 shadow-[var(--shadow-card)] md:p-6"
                >
                    <div className="grid gap-4 sm:grid-cols-3">
                        <label className="text-sm font-medium text-[#252525]">
                            From
                            <input
                                type="date"
                                name="date_from"
                                required
                                value={filters.date_from}
                                onChange={updateFilter}
                                className={inputClass}
                            />
                        </label>
                        <label className="text-sm font-medium text-[#252525]">
                            To
                            <input
                                type="date"
                                name="date_to"
                                required
                                value={filters.date_to}
                                onChange={updateFilter}
                                className={inputClass}
                            />
                        </label>
                        <label className="text-sm font-medium text-[#252525]">
                            Account
                            <select
                                value={accountId}
                                onChange={(event) => setAccountId(event.target.value)}
                                className={inputClass}
                            >
                                <option value="">All accounts</option>
                                {accounts.map((account) => (
                                    <option key={account.id} value={account.id}>
                                        {account.account_name ||
                                            account.account_type}{' '}
                                        · {account.account_number}
                                    </option>
                                ))}
                            </select>
                            {accountsError && (
                                <span className="mt-1 block text-xs text-[#B42318]">
                                    {accountsError}
                                </span>
                            )}
                        </label>
                    </div>

                    <label className="block text-sm font-medium text-[#252525]">
                        Your question
                        <textarea
                            value={question}
                            onChange={(event) => setQuestion(event.target.value)}
                            maxLength={MAX_ASSISTANT_QUESTION_LENGTH}
                            rows={3}
                            placeholder="For example: summarize my spending this month"
                            className={`${inputClass} resize-y`}
                        />
                    </label>

                    <div className="flex flex-wrap gap-2">
                        {suggestions.map((suggestion) => (
                            <button
                                key={suggestion}
                                type="button"
                                onClick={() => setQuestion(suggestion)}
                                className="rounded-full border border-[#E5E3DF] px-3 py-2 text-xs text-[#625E58] transition hover:border-[#E85028] hover:text-[#E85028]"
                            >
                                {suggestion}
                            </button>
                        ))}
                    </div>

                    {error && (
                        <p role="alert" className="text-sm text-[#B42318]">
                            {error}
                        </p>
                    )}
                    {warning && (
                        <p role="status" className="text-sm text-[#8A5A00]">
                            {warning}
                        </p>
                    )}

                    <div className="flex flex-wrap items-center gap-4">
                        <button
                            type="submit"
                            disabled={working || !question.trim()}
                            className="inline-flex items-center gap-2 rounded-xl bg-[#E85028] px-5 py-3 text-sm font-medium text-white transition hover:bg-[#C94320] disabled:cursor-not-allowed disabled:opacity-50"
                        >
                            <Send size={16} />
                            {working ? 'Working...' : 'Ask assistant'}
                        </button>
                        {working && (
                            <p role="status" className="text-sm text-[#77736F]">
                                {status}
                            </p>
                        )}
                    </div>
                </form>

                {answer && overview && (
                    <section
                        ref={answerRef}
                        aria-labelledby="assistant-answer-title"
                        className="space-y-5"
                    >
                        <article className="rounded-2xl border border-[#E5E3DF] bg-white p-5 shadow-[var(--shadow-card)] md:p-6">
                            <div className="flex items-center gap-3">
                                <span className="rounded-xl bg-[#FCECE7] p-3 text-[#E85028]">
                                    <Bot size={20} />
                                </span>
                                <div>
                                    <h2
                                        id="assistant-answer-title"
                                        className="font-semibold text-[#252525]"
                                    >
                                        Assistant summary
                                    </h2>
                                    <p className="text-xs text-[#77736F]">
                                        {overview.date_from} to {overview.date_to}
                                        {' · '}{overview.timezone}
                                    </p>
                                </div>
                            </div>
                            <p className="mt-5 whitespace-pre-wrap text-sm leading-7 text-[#393632]">
                                {answer}
                            </p>
                        </article>

                        <article className="rounded-2xl border border-[#E5E3DF] bg-white p-5">
                            <h2 className="font-semibold text-[#252525]">
                                Verified figures
                            </h2>
                            <p className="mt-1 text-xs text-[#77736F]">
                                Read-only values returned by your authenticated
                                analytics API. Transfers remain separate.
                            </p>
                            <div className="mt-4 grid gap-3 sm:grid-cols-2">
                                {overview.summary.map(({ currency, current }) => (
                                    <div
                                        key={currency}
                                        className="rounded-xl bg-[#F7F6F4] p-4 text-sm"
                                    >
                                        <p className="font-semibold text-[#252525]">
                                            {currency}
                                        </p>
                                        <dl className="mt-3 space-y-2 text-[#625E58]">
                                            <div className="flex justify-between gap-3">
                                                <dt>Money in</dt>
                                                <dd>{formatAnalyticsCurrency(current.money_in, currency)}</dd>
                                            </div>
                                            <div className="flex justify-between gap-3">
                                                <dt>Money out</dt>
                                                <dd>{formatAnalyticsCurrency(current.money_out, currency)}</dd>
                                            </div>
                                            <div className="flex justify-between gap-3">
                                                <dt>Net movement</dt>
                                                <dd>{formatAnalyticsCurrency(current.net_movement, currency)}</dd>
                                            </div>
                                            <div className="flex justify-between gap-3">
                                                <dt>Transfers</dt>
                                                <dd>{formatAnalyticsCurrency(current.transfer_volume, currency)}</dd>
                                            </div>
                                        </dl>
                                    </div>
                                ))}
                                {!overview.summary.length && (
                                    <p className="text-sm text-[#77736F]">
                                        No posted activity in this date range.
                                    </p>
                                )}
                            </div>
                        </article>
                    </section>
                )}
            </div>
        </AppLayout>
    )
}

export default Assistant
