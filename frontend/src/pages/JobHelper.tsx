import Chat from '../components/Chat'
import Tabs from '../components/Tabs'
import Applications from './job/Applications'
import JobAgent from './job/JobAgent'
import Jobs from './job/Jobs'

export default function JobHelper() {
  return (
    <>
      <h1>Job helper</h1>
      <Tabs
        tabs={[
          { name: 'Chat', content: <Chat endpoint="/api/job/chat" placeholder="Ask about resumes, interviews or applications" /> },
          { name: 'Jobs and resume', content: <Jobs /> },
          { name: 'Job agent', content: <JobAgent /> },
          { name: 'Applications', content: <Applications /> },
        ]}
      />
    </>
  )
}
