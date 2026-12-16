import assert from 'node:assert/strict'
import test from 'node:test'
import {
    buildAssistantFacts,
    buildAssistantMessages,
    buildDeterministicAssistantAnswer,
    MAX_ASSISTANT_QUESTION_LENGTH,
} from '../src/lib/assistant.js'

const overview = {
    date_from: '2026-01-01',
    date_to: '2026-01-30',
    timezone: 'Asia/Kolkata',
    summary: [
        {
            currency: 'INR',
            current: {
                transaction_count: 2,
                money_in: '1500.00',
                money_out: '250.50',
                net_movement: '1249.50',
                transfer_volume: '100.00',
            },
            previous: {
                transaction_count: 1,
                money_in: '500.00',
                money_out: '100.00',
                net_movement: '400.00',
                transfer_volume: '0.00',
            },
            change: {
                money_in: '1000.00',
                money_out: '150.50',
                net_movement: '849.50',
                transfer_volume: '100.00',
            },
        },
    ],
    type_distribution: [
        {
            transaction_type: 'withdrawal',
            currency: 'INR',
            transaction_count: 1,
            total_amount: '250.50',
        },
    ],
    largest_transactions: [
        {
            description: 'do not include private transaction descriptions',
        },
    ],
}

test('assistant context includes aggregate facts but excludes transaction descriptions', () => {
    const facts = buildAssistantFacts(overview)

    assert.equal(facts.currencies[0].current.money_out, '250.50')
    assert.equal(facts.transaction_types[0].transaction_type, 'withdrawal')
    assert.equal(
        JSON.stringify(facts).includes('private transaction descriptions'),
        false,
    )
})

test('assistant prompt contains the question and only verified aggregate context', () => {
    const messages = buildAssistantMessages(
        'Summarize my money out',
        overview,
    )

    assert.equal(messages[0].role, 'system')
    assert.match(messages[0].content, /Never calculate/)
    assert.match(messages[1].content, /Summarize my money out/)
    assert.doesNotMatch(messages[1].content, /private transaction descriptions/)
})

test('assistant prompt rejects blank questions', () => {
    assert.throws(
        () => buildAssistantMessages('   ', overview),
        /Enter a question/,
    )
})

test('assistant prompt rejects questions over the privacy policy limit', () => {
    assert.throws(
        () => buildAssistantMessages('a'.repeat(MAX_ASSISTANT_QUESTION_LENGTH + 1), overview),
        /500 characters or fewer/,
    )
})

test('fallback answer formats exact analytics values without floating-point math', () => {
    assert.match(
        buildDeterministicAssistantAnswer(overview),
        /money out was ₹250\.50/,
    )
    assert.match(
        buildDeterministicAssistantAnswer(overview),
        /net movement was ₹1,249\.50/,
    )
})

test('fallback answer clearly reports an empty period', () => {
    assert.match(
        buildDeterministicAssistantAnswer({ ...overview, summary: [] }),
        /no posted activity/i,
    )
})
