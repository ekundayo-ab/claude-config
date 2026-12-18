import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Toaster } from 'sonner'
import { SignUp } from './SignUp'
import { worker } from './mocks'
import './styles.css'

await worker.start({ quiet: true })
createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <SignUp />
    <Toaster position="top-center" richColors />
  </StrictMode>,
)
