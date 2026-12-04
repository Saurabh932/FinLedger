import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { zodResolver } from '@hookform/resolvers/zod'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Wallet, LoaderCircle } from 'lucide-react'

import { useAuth } from '../context/AuthContext'

const loginSchema = z.object({
    email: z.string().trim().email("Enter a valid email address"),
    password: z.string().min(1, "Password is required")
})

export default function Login() {
    const { login } = useAuth()
    const navigate = useNavigate()
    const location = useLocation()

    const [serverError, setServerError] = useState('')

    const {register, handleSubmit, formState: { errors, isSubmitting }} = useForm({
        resolver: zodResolver(loginSchema),
        defaultValues: {
            email:'',
            password:''
        }
    })

    const onSubmit = async (formData) => {
        setServerError('')

        try {
            await login(formData)

            const destination = location.state?.form?.pathname || '/dashboard'
            navigate(destination, { replace: true })
        }
        catch (error){
            setServerError(
                error.response?.data?.detail ||
                'Unable to sign in. Please try again.'
            )
        }
    }

    return (
        <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4 py-10">
            <div className='w-full max-w-md'>
                <div className='mb-8 text-center'>
                    <div className='mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-blue-600'>
                        <Wallet size={28} />
                    </div>

                    <h1 className="text-3xl font-bold">FinLedger</h1>

                    <p className="mt-2 text-sm text-slate-400">
                        Your financial management platform
                    </p>
                </div>

                <div className='rounded-2xl border border-slate-800 bg-slate-900 p-7 shadow-xl'>
                    <h2 className='text-xl font-semibold'>Welcome back</h2>

                    <p className='mb-6  mt-1 text-sm text-slate-400'>
                        Sign in to access your account
                    </p>

                    {serverError  &&(
                        <div role='alert' className='mb-5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300'>
                            {serverError}
                        </div>
                    )}

                    <form onSubmit={handleSubmit(onSubmit)} className='space-y-5'>
                        <div>
                            <label htmlFor="email" className='mb-2 block text-sm font-medium'>
                                Email address
                            </label>
                            <input type="email" id='email' autoComplete='email' placeholder='your_email@gmail.com' {...register('email')}
                            className='w-full rounded-lg border border-slate-700 bg-slate-950 px-4 py-3 text-sm outline-none transition focus:border-blue-500' />

                            {errors.email && (
                                <p className='mt-1 text-xs text-red-400'>
                                    {errors.email.message}
                                </p>
                            )}
                        </div>

                        <div>
                            <label htmlFor="password" className='mb-2 block text-sm font-medium'>
                                Password
                            </label>

                            <input id='password' type="password" autoComplete='current-password' placeholder='Enter your password'
                            {...register('password')} className='w-full rounded-lg border border-slate-700 bg-slate-950 px-4 py-3 text-sm outline-none transition focus:border-blue-500' />

                            {errors.password && (
                                <p className='mt-1 text-xs text-red-400'>
                                    {errors.password.message}
                                </p>
                            )}
                        </div>

                        <button type="submit" disabled={isSubmitting} className='flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-3 text-sm font-semibold transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-60'>
                            {isSubmitting && (
                                <LoaderCircle size={18} className='animate-spin' />
                            )}

                            {isSubmitting ? 'Signing in...' : 'Sign in'}
                        </button>
                    </form>

                    <p className='mt-6 text-center text-sm text-slate-400'>
                        Don't have an account?{' '}
                        <Link to="/register" className='font-medium text-blue-400 hover:text-blue-300'>
                            Create an account
                        </Link>
                    </p>
                </div>
            </div>
        </div>
    )
}