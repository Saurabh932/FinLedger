import { pipeline } from '@huggingface/transformers'

const MODEL_ID = 'HuggingFaceTB/SmolLM2-135M-Instruct'
const MAX_ASSISTANT_ANSWER_LENGTH = 1200
let generatorPromise

async function getGenerator(requestId) {
    if (!generatorPromise) {
        self.postMessage({
            type: 'status',
            requestId,
            message:
                'Loading the local model. The first run downloads model files from Hugging Face.',
        })
        generatorPromise = pipeline('text-generation', MODEL_ID, {
            device: 'wasm',
            dtype: 'q4',
        })
    }

    try {
        return await generatorPromise
    } catch (error) {
        generatorPromise = undefined
        throw error
    }
}

self.addEventListener('message', async ({ data }) => {
    const { requestId, messages, type } = data
    try {
        const generator = await getGenerator(requestId)
        if (type === 'preload') {
            self.postMessage({ type: 'ready', requestId })
            return
        }
        self.postMessage({
            type: 'status',
            requestId,
            message: 'Preparing a local summary...',
        })
        const result = await generator(messages, {
            max_new_tokens: 96,
            do_sample: false,
        })
        const generatedText = result?.[0]?.generated_text
        const answer = Array.isArray(generatedText)
            ? generatedText.at(-1)?.content
            : generatedText

        if (typeof answer !== 'string' || !answer.trim()) {
            throw new Error('The local model returned an empty answer.')
        }

        self.postMessage({
            type: 'result',
            requestId,
            answer: answer.trim().slice(0, MAX_ASSISTANT_ANSWER_LENGTH),
        })
    } catch {
        self.postMessage({
            type: 'error',
            requestId,
            message:
                'The local model is unavailable. A verified summary is shown instead.',
        })
    }
})
