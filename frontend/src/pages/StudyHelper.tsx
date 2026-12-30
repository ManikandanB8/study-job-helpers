import Chat from '../components/Chat'
import Tabs from '../components/Tabs'
import Notes from './study/Notes'
import Plans from './study/Plans'

export default function StudyHelper() {
  return (
    <>
      <h1>Study helper</h1>
      <Tabs
        tabs={[
          { name: 'Chat', content: <Chat endpoint="/api/study/chat" placeholder="Ask about anything you are studying" /> },
          { name: 'Notes', content: <Notes /> },
          { name: 'Tutor agent', content: <Chat endpoint="/api/study/agent" placeholder="Try: quiz me on my notes, or ask a question about them" /> },
          { name: 'Exam plan', content: <Plans /> },
        ]}
      />
    </>
  )
}
