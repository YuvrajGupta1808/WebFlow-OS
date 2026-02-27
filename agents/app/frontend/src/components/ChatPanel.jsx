import { useEffect, useRef } from 'react';
import { parseBold } from '../utils/eventUtils';

export function ChatPanel({
  messages,
  inputValue,
  setInputValue,
  onSendText,
  connected,
}) {
  const messagesEndRef = useRef(null);
  
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSubmit = (e) => {
    e.preventDefault();
    const text = inputValue?.trim();
    if (text && onSendText) {
      onSendText(text);
      setInputValue?.('');
    }
  };

  return (
    <>
      <div className="panel-header">
        <div className="panel-header-left">
          <div>
            <div className="panel-title">Voice Agent</div>
            <div className="panel-subtitle">Real-time voice • Tavily Search</div>
          </div>
        </div>
        <div className="panel-actions">
          <span style={{ 
            fontSize: '12px', 
            color: connected ? 'var(--success)' : 'var(--error)',
            display: 'flex',
            alignItems: 'center',
            gap: '6px'
          }}>
            <span style={{
              width: '8px',
              height: '8px',
              borderRadius: '50%',
              background: connected ? 'var(--success)' : 'var(--error)'
            }} />
            {connected ? 'Connected' : 'Disconnected'}
          </span>
        </div>
      </div>
      
      <div className="messages-area">
        {messages.length === 0 && (
          <div className="simple-chat-empty">
            <div className="empty-text">Start a voice conversation</div>
            <div className="empty-hint">Use the microphone button in the sidebar to begin</div>
          </div>
        )}
        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}
        <div ref={messagesEndRef} />
      </div>
      
      <div className="simple-chat-input-area">
        <input
          type="text"
          value={inputValue || ''}
          onChange={(e) => setInputValue?.(e.target.value)}
          onKeyPress={(e) => e.key === 'Enter' && !e.shiftKey && (e.preventDefault(), handleSubmit(e))}
          placeholder="Type a message..."
          disabled={!connected}
          className="simple-chat-input"
        />
        <button 
          onClick={handleSubmit} 
          disabled={!connected || !inputValue?.trim()}
          className="simple-chat-send"
        >
          →
        </button>
      </div>
    </>
  );
}

function MessageBubble({ message }) {
  const { type, text, imageDataUrl, isPartial, isTranscription, interrupted, thinking } = message;
  
  if (type === 'system') {
    return <div className="system-message">{text}</div>;
  }
  
  const isUser = type === 'user';
  
  return (
    <div className={`message ${isUser ? 'user' : 'agent'} ${isTranscription ? 'transcription' : ''} ${interrupted ? 'interrupted' : ''} ${thinking ? 'thinking' : ''}`}>
      {thinking && <div className="bubble-label">Thinking</div>}
      <div className={`bubble ${imageDataUrl ? 'image-bubble' : ''}`}>
        {imageDataUrl ? (
          <img src={imageDataUrl} className="bubble-image" alt="Shared" />
        ) : (
          <p className="bubble-text">
            {parseBold(text ?? '').map((seg, i) =>
              seg.type === 'bold' ? <strong key={i}>{seg.content}</strong> : <span key={i}>{seg.content}</span>
            )}
            {isPartial && !isUser && <span className="typing-indicator" />}
          </p>
        )}
      </div>
    </div>
  );
}
