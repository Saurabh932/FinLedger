import assert from 'node:assert/strict'
import test from 'node:test'
import { getApiErrorMessage } from '../src/lib/api-error.js'

test('formats Pydantic validation detail arrays as readable text', () => {
    const message = getApiErrorMessage({
        response: {
            status: 422,
            data: {
                detail: [
                    {
                        loc: ['body', 'amount'],
                        msg: 'Input should be greater than 0',
                    },
                    {
                        loc: ['body', 'description'],
                        msg: 'String should have at most 255 characters',
                    },
                ],
            },
        },
    })

    assert.equal(
        message,
        'amount: Input should be greater than 0; description: String should have at most 255 characters',
    )
})

test('uses clear messages for insufficient funds and HTTP failures', () => {
    assert.match(
        getApiErrorMessage({
            response: {
                status: 409,
                data: { detail: 'Insufficient account balance.' },
            },
        }),
        /Insufficient balance/,
    )
    assert.equal(
        getApiErrorMessage({ response: { status: 404, data: {} } }),
        'The selected account or transaction could not be found.',
    )
    assert.equal(
        getApiErrorMessage({ response: { status: 500, data: {} } }),
        'The server could not complete the transaction. Please try again.',
    )
})

test('provides useful fallback messages for supported HTTP statuses', () => {
    const expected = new Map([
        [400, 'The transaction request is invalid. Check the amount and account details.'],
        [401, 'Your session has expired. Sign in again.'],
        [403, 'You are not allowed to perform this action.'],
        [409, 'The transaction conflicts with the current account state.'],
        [422, 'Some transaction fields are invalid. Review them and try again.'],
    ])

    for (const [status, message] of expected) {
        assert.equal(
            getApiErrorMessage({ response: { status, data: {} } }),
            message,
        )
    }
})

test('reports network errors without requiring an HTTP response', () => {
    assert.equal(
        getApiErrorMessage({ request: {} }),
        'Unable to reach the server. Check your connection and try again.',
    )
    assert.equal(
        getApiErrorMessage({ code: 'ECONNABORTED' }),
        'The request timed out. Please try again.',
    )
})
