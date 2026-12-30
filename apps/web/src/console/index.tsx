import type { PageProps } from '../types'
import Activity from './Activity'
import Datasets from './Datasets'
import Evaluation from './Evaluation'
import Investigation from './Investigation'
import Models from './Models'
import Monitoring from './Monitoring'
import Review from './Review'
import Settings from './Settings'
import Training from './Training'

const routes = {
  activity: Activity,
  datasets: Datasets,
  evaluation: Evaluation,
  investigate: Investigation,
  models: Models,
  monitoring: Monitoring,
  review: Review,
  settings: Settings,
  training: Training,
}

export default function Console(props: PageProps) {
  const Page = routes[props.page as keyof typeof routes]
  return <div className="cx">
    {Page ? <Page key={props.state.workspace.id} {...props}/> :
      <button className="btn" onClick={() => props.go('/app/overview')}>Return to overview</button>}
  </div>
}
