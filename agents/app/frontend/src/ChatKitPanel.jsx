import { useEffect, useRef, useState } from 'react';

export function ChatKitPanel() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    fetch('http://localhost:8000/session')
      .then(res => res.json())
      .then(data => {
        setSessionId(data.session_id);
        console.log('Using session:', data.session_id);
      })
      .catch(err => console.error('Error fetching session:', err));
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    const eventSource = new EventSource('http://localhost:8000/tools/stream');
    
    eventSource.addEventListener('tool-call', (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.name === 'ask_chat_agent') {
          const args = JSON.parse(data.arguments || '{}');
          
          if (data.status === 'calling' && args.question) {
            setMessages(prev => [...prev, {
              id: data.id,
              role: 'user',
              content: args.question,
              source: 'voice',
              timestamp: new Date().toLocaleTimeString(),
            }]);
          } else if (data.status === 'completed' && data.output) {
            setMessages(prev => [...prev, {
              id: data.id + '-response',
              role: 'assistant',
              content: data.output,
              source: 'voice',
              timestamp: new Date().toLocaleTimeString(),
            }]);
          }
        }
      } catch (e) {
        console.error('Error parsing tool call event:', e);
      }
    });

    return () => eventSource.close();
  }, []);

  const sendMessage = async () => {
    if (!input.trim() || isLoading) return;

    const userMessage = {
      id: Date.now().toString(),
      role: 'user',
      content: input.trim(),
      source: 'user',
      timestamp: new Date().toLocaleTimeString(),
    };

    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setIsLoading(true);

    try {
      const response = await fetch('http://localhost:8000/chatkit/query', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: userMessage.content }),
      });

      const data = await response.json();
      
      setMessages(prev => [...prev, {
        id: Date.now().toString() + '-response',
        role: 'assistant',
        content: data.response || data.error || 'No response',
        source: 'user',
        timestamp: new Date().toLocaleTimeString(),
      }]);
    } catch (error) {
      setMessages(prev => [...prev, {
        id: Date.now().toString() + '-error',
        role: 'assistant',
        content: `Error: ${error.message}`,
        source: 'user',
        timestamp: new Date().toLocaleTimeString(),
      }]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <div className="simple-chat-panel">
      <div className="panel-header">
        <div className="panel-header-left">
          <div>
            <div className="panel-title">Chat Agent</div>
            <div className="panel-subtitle">Neo4j Memory • Yutori Search</div>
          </div>
        </div>
        {sessionId && (
          <div className="panel-actions">
            <span style={{ fontSize: '11px', color: 'var(--primary)', fontFamily: 'monospace' }}>
              {sessionId.split('-').slice(-1)[0]}
            </span>
          </div>
        )}
      </div>
      
      <div className="simple-chat-messages">
        {messages.length === 0 && (
          <div className="simple-chat-empty">
            <div className="empty-text">Chat with the AI agent</div>
            <div className="empty-hint">Type a message or ask the voice agent a question</div>
          </div>
        )}
        
        {messages.map((msg) => (
          <div key={msg.id} className={`simple-chat-message ${msg.role} ${msg.source}`}>
            <div className="message-header">
              <span className="message-source">
                {msg.role === 'user' 
                  ? (msg.source === 'voice' ? 'Voice Agent' : 'You')
                  : 'Chat Agent'
                }
              </span>
              <span className="message-time">{msg.timestamp}</span>
            </div>
            <div className="message-content">{msg.content}</div>
          </div>
        ))}
        
        {isLoading && (
          <div className="simple-chat-message assistant loading">
            <div className="message-header">
              <span className="message-source">Chat Agent</span>
            </div>
            <div className="message-content">
              <span className="typing-indicator">Thinking</span>
            </div>
          </div>
        )}
        
        <div ref={messagesEndRef} />
      </div>
      
      <div className="simple-chat-input-area">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyPress={handleKeyPress}
          placeholder="Type a message..."
          disabled={isLoading}
          className="simple-chat-input"
        />
        <button 
          onClick={sendMessage} 
          disabled={isLoading || !input.trim()}
          className="simple-chat-send"
        >
          {isLoading ? '...' : '→'}
        </button>
      </div>
    </div>
  );
}
