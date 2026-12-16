
import api from '../lib/api'

export const getAccounts = async (includeClosed = false) => {
    const response = await api.get('/accounts', {
        params: { include_closed: includeClosed },
    })
    return response.data
}

export const createAccount = async (payload) => {
    const response = await api.post('/accounts', payload)
    return response.data
}

export const deposit = async (payload, idempotencyKey) => {
    const response = await api.post('/transactions/deposit', payload, {
        headers: { 'Idempotency-Key': idempotencyKey },
    })
    return response.data
}

export const withdraw = async (payload, idempotencyKey) => {
    const response = await api.post('/transactions/withdrawal', payload, {
        headers: { 'Idempotency-Key': idempotencyKey },
    })
    return response.data
}

export const transfer = async (payload, idempotencyKey) => {
    const response = await api.post('/transactions/transfer', payload, {
        headers: { 'Idempotency-Key': idempotencyKey },
    })
    return response.data
}

export const reverseTransaction = async (transactionId, idempotencyKey) => {
    const response = await api.post(
        `/transactions/${transactionId}/reverse`,
        null,
        { headers: { 'Idempotency-Key': idempotencyKey } },
    )
    return response.data
}

export const getTransactionHistory = async (params = {}) => {
    const response = await api.get('/transactions/history', { params })
    return response.data
}

export const getTransactionSummary = async (params = {}) => {
    const response = await api.get('/transactions/summary', { params })
    return response.data
}

export const getTransactionDetail = async (transactionId) => {
    const response = await api.get(`/transactions/${transactionId}`)
    return response.data
}
