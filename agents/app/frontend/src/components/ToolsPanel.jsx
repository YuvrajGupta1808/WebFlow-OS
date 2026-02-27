import { useEffect, useState } from 'react';

export function ToolsPanel() {
  const [toolCalls, setToolCalls] = useState([]);

  useEffect(() => {
    const eventSource = new EventSource('http://localhost:8000/tools/stream');
    
    eventSource.addEventListener('tool-call', (event) => {
      try {
        const toolData = JSON.parse(event.data);
        setToolCalls(prev => {
          const existingIndex = prev.findIndex(call => call.id === toolData.id);
          if (existingIndex >= 0) {
            const updated = [...prev];
            updated[existingIndex] = toolData;
            return updated;
          } else {
            return [...prev, toolData];
          }
        });
      } catch (err) {
        console.error('Error parsing tool event:', err);
      }
    });

    eventSource.onerror = (error) => {
      console.error('SSE error:', error);
    };

    return () => eventSource.close();
  }, []);

  const clearTools = () => setToolCalls([]);

  return (
    <>
      <div className="panel-header">
        <div className="panel-header-left">
          <div>
            <div className="panel-title">Tool Calls</div>
            <div className="panel-subtitle">Agent function executions</div>
          </div>
        </div>
        <div className="panel-actions">
          <button onClick={clearTools} className="btn btn-sm btn-ghost">Clear</button>
        </div>
      </div>
      
      <div className="tools-content">
        {toolCalls.length === 0 ? (
          <div className="tools-empty">
            <p>No tools called yet</p>
            <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '8px' }}>
              Ask the agent to search the web or perform actions
            </p>
          </div>
        ) : (
          <div className="tools-list">
            {toolCalls.map((call) => (
              <div key={call.id} className={`tool-call tool-call-${call.status}`}>
                <div className="tool-call-header">
                  <div className="tool-call-name">
                    <span className="tool-call-name-text">{call.name}</span>
                  </div>
                  <span className="tool-call-timestamp">
                    {new Date(call.timestamp).toLocaleTimeString()}
                  </span>
                </div>
                
                {call.arguments && (
                  <div className="tool-call-section">
                    <div className="tool-call-section-title">Arguments</div>
                    <pre className="tool-call-code">
                      {JSON.stringify(JSON.parse(call.arguments), null, 2)}
                    </pre>
                  </div>
                )}
                
                {call.output && (
                  <div className="tool-call-section">
                    <div className="tool-call-section-title">Output</div>
                    <div className="tool-call-output">
                      {call.output.length > 300 ? call.output.substring(0, 300) + '...' : call.output}
                    </div>
                  </div>
                )}
                
                <div className="tool-call-status">
                  {call.status === 'calling' ? (
                    <span className="tool-status-badge tool-status-calling">Calling...</span>
                  ) : call.status === 'error' ? (
                    <span className="tool-status-badge tool-status-error">Error</span>
                  ) : (
                    <span className="tool-status-badge tool-status-completed">Completed</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
