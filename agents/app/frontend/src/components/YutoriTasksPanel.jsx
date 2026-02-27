import { useEffect, useState } from 'react';

export function YutoriTasksPanel() {
  const [tasks, setTasks] = useState([]);
  const [selectedTask, setSelectedTask] = useState(null);

  useEffect(() => {
    fetchTasks();
    const interval = setInterval(fetchTasks, 5000);
    return () => clearInterval(interval);
  }, []);

  const fetchTasks = async () => {
    try {
      const response = await fetch('http://localhost:8000/yutori/tasks');
      const data = await response.json();
      setTasks(data.tasks || []);
    } catch (error) {
      console.error('Error fetching Yutori tasks:', error);
    }
  };

  const getStatusColor = (status) => {
    switch (status) {
      case 'succeeded': return 'var(--success)';
      case 'failed': return 'var(--error)';
      case 'running': return 'var(--primary)';
      case 'queued': return 'var(--warning)';
      default: return 'var(--text-muted)';
    }
  };

  const getStatusIcon = (status) => {
    switch (status) {
      case 'succeeded': return '✓';
      case 'failed': return '✗';
      case 'running': return '⟳';
      case 'queued': return '⋯';
      default: return '?';
    }
  };

  const parseResult = (result) => {
    if (!result) return null;
    
    // Remove <pre> tags if present
    let cleaned = result.replace(/<\/?pre>/g, '');
    
    // Split into lines for processing
    const lines = cleaned.split('\n');
    const formatted = [];
    
    for (let i = 0; i < lines.length; i++) {
      let line = lines[i];
      
      // Skip empty lines at start
      if (formatted.length === 0 && line.trim() === '') continue;
      
      // Format headers (must check #### before ###, ### before ##)
      if (line.startsWith('####')) {
        line = line.replace(/^####\s*/, '').replace(/\*\*/g, '');
        formatted.push({ type: 'h4', text: line });
      } else if (line.startsWith('###')) {
        line = line.replace(/^###\s*/, '').replace(/\*\*/g, '');
        formatted.push({ type: 'h3', text: line });
      } else if (line.startsWith('##')) {
        line = line.replace(/^##\s*/, '').replace(/\*\*/g, '');
        formatted.push({ type: 'h2', text: line });
      } else if (line.startsWith('#')) {
        line = line.replace(/^#\s*/, '').replace(/\*\*/g, '');
        formatted.push({ type: 'h1', text: line });
      } else if (line.trim().startsWith('- ') || line.trim().startsWith('* ')) {
        // Handle list items with indentation
        const indent = line.search(/\S/);
        line = line.trim().replace(/^[-*]\s*/, '').replace(/\*\*/g, '');
        formatted.push({ type: 'li', text: line, indent: Math.floor(indent / 2) });
      } else {
        // Regular text - remove bold markers
        line = line.replace(/\*\*/g, '');
        formatted.push({ type: 'p', text: line });
      }
    }
    
    return formatted;
  };

  const renderResult = (result) => {
    const parsed = parseResult(result);
    if (!parsed) return null;
    
    return (
      <div style={{ fontSize: '13px', lineHeight: '1.7' }}>
        {parsed.map((item, idx) => {
          if (item.type === 'h1') {
            return (
              <div key={idx} style={{ 
                fontWeight: '700', 
                fontSize: '16px', 
                marginTop: idx > 0 ? '20px' : '0',
                marginBottom: '12px',
                color: 'var(--text-primary)',
                borderBottom: '2px solid var(--primary)',
                paddingBottom: '6px'
              }}>
                {item.text}
              </div>
            );
          }
          if (item.type === 'h2') {
            return (
              <div key={idx} style={{ 
                fontWeight: '600', 
                fontSize: '15px', 
                marginTop: idx > 0 ? '16px' : '0',
                marginBottom: '8px',
                color: 'var(--text-primary)',
                borderBottom: '1px solid var(--border)',
                paddingBottom: '4px'
              }}>
                {item.text}
              </div>
            );
          }
          if (item.type === 'h3') {
            return (
              <div key={idx} style={{ 
                fontWeight: '600', 
                fontSize: '14px', 
                marginTop: idx > 0 ? '12px' : '0',
                marginBottom: '6px',
                color: 'var(--text-primary)'
              }}>
                {item.text}
              </div>
            );
          }
          if (item.type === 'h4') {
            return (
              <div key={idx} style={{ 
                fontWeight: '500', 
                fontSize: '13px', 
                marginTop: idx > 0 ? '8px' : '0',
                marginBottom: '4px',
                color: 'var(--text-secondary)'
              }}>
                {item.text}
              </div>
            );
          }
          if (item.type === 'li') {
            return (
              <div key={idx} style={{ 
                paddingLeft: `${16 + (item.indent * 16)}px`,
                marginBottom: '4px',
                color: 'var(--text-secondary)'
              }}>
                • {item.text}
              </div>
            );
          }
          // Regular paragraph
          if (item.text.trim() === '') {
            return <div key={idx} style={{ height: '8px' }} />;
          }
          return (
            <div key={idx} style={{ 
              marginBottom: '4px',
              color: 'var(--text-secondary)'
            }}>
              {item.text}
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <>
      <div className="panel-header">
        <div className="panel-header-left">
          <div>
            <div className="panel-title">Yutori Tasks</div>
            <div className="panel-subtitle">{tasks.length} browsing & research tasks</div>
          </div>
        </div>
      </div>

      <div className="tools-content">
        {tasks.length === 0 ? (
          <div className="tools-empty">
            <p>No tasks yet</p>
            <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '8px' }}>
              Ask the chat agent to browse or research the web
            </p>
          </div>
        ) : (
          <div className="tools-list">
            {tasks.map((task) => (
              <div
                key={task.task_id}
                className={`tool-call tool-call-${task.status} ${selectedTask?.task_id === task.task_id ? 'selected' : ''}`}
                onClick={() => setSelectedTask(selectedTask?.task_id === task.task_id ? null : task)}
                style={{ cursor: 'pointer' }}
              >
                <div className="tool-call-header">
                  <div className="tool-call-name">
                    <span style={{ color: getStatusColor(task.status), fontSize: '16px', fontWeight: 'bold' }}>
                      {getStatusIcon(task.status)}
                    </span>
                    <span className="tool-call-name-text">{task.task_type}</span>
                  </div>
                  <span className="tool-call-timestamp">
                    {new Date(task.created_at).toLocaleTimeString()}
                  </span>
                </div>

                <div className="tool-call-section">
                  <div className="tool-call-section-title">Task</div>
                  <div className="tool-call-output">
                    {task.task || task.query || 'No description'}
                  </div>
                </div>

                {task.start_url && (
                  <div className="tool-call-section">
                    <div className="tool-call-section-title">Start URL</div>
                    <div className="tool-call-output" style={{ fontFamily: 'monospace', fontSize: '11px' }}>
                      {task.start_url}
                    </div>
                  </div>
                )}

                {selectedTask?.task_id === task.task_id && task.result && (
                  <div className="tool-call-section">
                    <div className="tool-call-section-title">Result</div>
                    <div 
                      className="tool-call-output" 
                      style={{ 
                        maxHeight: '400px', 
                        overflowY: 'auto',
                        padding: '12px',
                        background: 'var(--bg-page)'
                      }}
                    >
                      {renderResult(task.result)}
                    </div>
                  </div>
                )}

                {selectedTask?.task_id === task.task_id && task.completed_at && (
                  <div className="tool-call-section">
                    <div className="tool-call-section-title">Completed</div>
                    <div className="tool-call-output">
                      {new Date(task.completed_at).toLocaleString()}
                    </div>
                  </div>
                )}

                <div className="tool-call-status">
                  <span 
                    className={`tool-status-badge ${
                      task.status === 'queued' ? 'tool-status-calling' :
                      task.status === 'running' ? 'tool-status-calling' :
                      task.status === 'failed' ? 'tool-status-error' :
                      'tool-status-completed'
                    }`}
                  >
                    {task.status}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
