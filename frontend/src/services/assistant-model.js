let worker
let nextRequestId = 0
let modelLoadPromise
const pendingRequests = new Map()
const modelStateListeners = new Set()
let modelState = {
    status: 'idle',
    message: 'Preparing the local assistant...',
}

function setModelState(nextState) {
    modelState = nextState
    for (const listener of modelStateListeners) {
        listener(modelState)
    }
}

export function getLocalAssistantModelState() {
    return modelState
}

export function subscribeToLocalAssistantModel(listener) {
    modelStateListeners.add(listener)
    return () => modelStateListeners.delete(listener)
}

function rejectPendingRequests(message) {
    for (const request of pendingRequests.values()) {
        request.reject(new Error(message))
    }
    pendingRequests.clear()
}

function handleWorkerMessage({ data }) {
    const request = pendingRequests.get(data.requestId)
    if (!request) return

    if (data.type === 'status') {
        request.onStatus(data.message)
        if (request.kind === 'preload') {
            setModelState({ status: 'loading', message: data.message })
        }
        return
    }

    pendingRequests.delete(data.requestId)
    if (data.type === 'ready') {
        request.resolve()
    } else if (data.type === 'result') {
        request.resolve(data.answer)
    } else {
        request.reject(new Error(data.message))
    }
}

function getWorker() {
    if (worker) return worker
    if (typeof Worker === 'undefined') {
        throw new Error('This browser does not support local model inference.')
    }

    worker = new Worker(
        new URL('../workers/assistant.worker.js', import.meta.url),
        { type: 'module' },
    )
    worker.addEventListener('message', handleWorkerMessage)
    worker.addEventListener('error', () => {
        rejectPendingRequests('The local model worker stopped unexpectedly.')
        worker?.terminate()
        worker = undefined
    })
    return worker
}

function sendWorkerRequest(type, payload = {}, onStatus = () => {}) {
    const requestId = ++nextRequestId
    const modelWorker = getWorker()

    return new Promise((resolve, reject) => {
        pendingRequests.set(requestId, { resolve, reject, onStatus, kind: type })
        try {
            modelWorker.postMessage({ requestId, type, ...payload })
        } catch (error) {
            pendingRequests.delete(requestId)
            reject(error)
        }
    })
}

export function preloadLocalAssistantModel() {
    if (modelState.status === 'ready') return Promise.resolve()
    if (modelLoadPromise) return modelLoadPromise

    setModelState({
        status: 'loading',
        message:
            'Downloading the private local model. This happens once per browser.',
    })
    modelLoadPromise = sendWorkerRequest('preload')
        .then(() => {
            setModelState({ status: 'ready', message: 'Local model is ready.' })
        })
        .catch((error) => {
            setModelState({ status: 'unavailable', message: error.message })
            throw error
        })
        .finally(() => {
            modelLoadPromise = undefined
        })

    return modelLoadPromise
}

export function generateLocalAssistantAnswer(messages, onStatus = () => {}) {
    return sendWorkerRequest('generate', { messages }, onStatus)
}
