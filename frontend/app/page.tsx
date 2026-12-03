import Dashboard from '../components/dashboard';
import { isHostedDemo } from '../lib/hosting';

export default function Home() {
  return <Dashboard hostedDemo={isHostedDemo()} />;
}
