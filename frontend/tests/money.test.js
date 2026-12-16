import assert from 'node:assert/strict'
import test from 'node:test'
import { formatMoney, isZeroMoney } from '../src/lib/money.js'

test('formats decimal values without converting through floating point', () => {
    assert.equal(formatMoney('9007199254740993.05'), '₹9,00,71,99,25,47,40,993.05')
    assert.equal(formatMoney('1200'), '₹1,200.00')
})

test('recognizes zero balances using decimal strings', () => {
    assert.equal(isZeroMoney('0.00'), true)
    assert.equal(isZeroMoney('000.0'), true)
    assert.equal(isZeroMoney('0.01'), false)
    assert.equal(isZeroMoney('-0.00'), false)
})

test('rejects unexpected decimal precision instead of truncating it', () => {
    assert.throws(() => formatMoney('1.234'), TypeError)
})
