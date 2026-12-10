
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { zodResolver } from '@hookform/resolvers/zod'
import { Link } from 'react-router-dom'
import { Wallet, LoaderCircle } from 'lucide-react'

import { registerUser } from '../services/auth.service'

const registerSchema = z.object({
  full_name: z
    .string()
    .trim()
    .min(2, 'Name must contain at least 2 characters')
    .max(100, 'Name cannot exceed 100 characters'),

  email: z
    .string()
    .trim()
    .email('Enter a valid email address'),

  password: z
    .string()
    .min(8, 'Password must contain at least 8 characters')
    .max(128, 'Password is too long'),
})

const inputClass =
  'w-full rounded-lg border border-[#E5E3DF] bg-white px-4 py-3 text-sm text-[#252525] placeholder:text-[#A09B95] outline-none transition focus:border-[#E85028] focus:ring-2 focus:ring-[#E85028]/10'

export default function Register() {
  const [serverError, setServerError] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    reset,
  } = useForm({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      full_name: '',
      email: '',
      password: '',
    },
  })

  const onSubmit = async (formData) => {
    setServerError('')
    setSuccessMessage('')

    try {
      await registerUser(formData)

      setSuccessMessage(
        'Your account has been created successfully!'
      )

      reset()
    } catch (error) {
      const message =
        error.response?.data?.detail ||
        'Unable to create your account. Please try again.'

      setServerError(message)
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#F4F4F2] px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-[#E85028] text-white shadow-[var(--shadow-card)]">
            <Wallet size={27} />
          </div>

          <h1 className="text-3xl font-semibold tracking-tight text-[#252525]">
            FinLedger
          </h1>

          <p className="mt-2 text-sm text-[#77736F]">
            Create your financial management account
          </p>
        </div>

        <section className="rounded-2xl border border-[#E5E3DF] bg-white p-7 shadow-[var(--shadow-card)] sm:p-8">
          <h2 className="text-xl font-semibold text-[#252525]">
            Create an account
          </h2>

          <p className="mb-6 mt-1 text-sm text-[#77736F]">
            Enter your details to get started.
          </p>

          {serverError && (
            <div
              role="alert"
              className="mb-5 rounded-lg border border-[#B94B45]/20 bg-[#F9ECEA] p-3 text-sm text-[#B94B45]"
            >
              {serverError}
            </div>
          )}

          {successMessage && (
            <div
              role="status"
              className="mb-5 rounded-lg border border-[#398365]/20 bg-[#EAF4EE] p-3 text-sm text-[#398365]"
            >
              {successMessage}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
            <div>
              <label
                htmlFor="full_name"
                className="mb-2 block text-sm font-medium text-[#252525]"
              >
                Full name
              </label>

              <input
                id="full_name"
                type="text"
                autoComplete="name"
                placeholder="John Doe"
                {...register('full_name')}
                className={inputClass}
              />

              {errors.full_name && (
                <p className="mt-1 text-xs text-[#B94B45]">
                  {errors.full_name.message}
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="email"
                className="mb-2 block text-sm font-medium text-[#252525]"
              >
                Email address
              </label>

              <input
                id="email"
                type="email"
                autoComplete="email"
                placeholder="john@example.com"
                {...register('email')}
                className={inputClass}
              />

              {errors.email && (
                <p className="mt-1 text-xs text-[#B94B45]">
                  {errors.email.message}
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="password"
                className="mb-2 block text-sm font-medium text-[#252525]"
              >
                Password
              </label>

              <input
                id="password"
                type="password"
                autoComplete="new-password"
                placeholder="At least 8 characters"
                {...register('password')}
                className={inputClass}
              />

              {errors.password && (
                <p className="mt-1 text-xs text-[#B94B45]">
                  {errors.password.message}
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#E85028] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#914722] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting && (
                <LoaderCircle size={18} className="animate-spin" />
              )}
              {isSubmitting ? 'Creating account...' : 'Create account'}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-[#77736F]">
            Already have an account?{' '}
            <Link
              to="/login"
              className="font-semibold text-[#E85028] hover:text-[#914722]"
            >
              Sign in
            </Link>
          </p>
        </section>

        <p className="mt-6 text-center text-xs text-[#A09B95]">
          FinLedger · Secure financial management
        </p>
      </div>
    </main>
  )
}
