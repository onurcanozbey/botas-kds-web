import { Footer, Header } from './components/Header'
import { Dashboard } from './components/Dashboard'

export default function App() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-100">
      <Header />
      <div className="flex-1">
        <Dashboard />
      </div>
      <Footer />
    </div>
  )
}
