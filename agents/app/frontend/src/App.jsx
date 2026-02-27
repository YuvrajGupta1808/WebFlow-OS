import { useCallback, useEffect, useRef, useState } from 'react';
import './App.css';
import { ChatKitPanel } from './ChatKitPanel';
import { ChatPanel } from './components/ChatPanel';
import { ConsolePanel } from './components/ConsolePanel';
import { GraphPanel } from './components/GraphPanel';
import { ToolsPanel } from './components/ToolsPanel';
import { YutoriTasksPanel } from './components/YutoriTasksPanel';
import { useAudio } from './hooks/useAudio';
import { useScreenShare } from './hooks/useScreenShare';
import { useWebSocket } from './hooks/useWebSocket';
import {
    cleanCJKSpaces,
    formatTimestamp,
    sanitizeEventForDisplay,
} from './utils/eventUtils';

function makeId() {
  return Math.random().toString(36).substring(7);
}

const THINKING_PATTERN = /^\s*\*\*[^*]+\*\*/;
function isThinkingText(text) {
  return typeof text === 'string' && THINKING_PATTERN.test(text.trim());
}

function getEventSummary(adkEvent) {
  const author = adkEvent.author || 'system';
  if (adkEvent.turnComplete) return { summary: 'Turn Complete', emoji: '✅', author, eventKind: 'system' };
  if (adkEvent.interrupted) return { summary: 'Interrupted', emoji: '⏸️', author, eventKind: 'system' };
  if (adkEvent.inputTranscription) {
    const t = adkEvent.inputTranscription.text || '';
    return { summary: `Input: "${t.length > 50 ? t.slice(0, 50) + '...' : t}"`, emoji: '🎤', author, eventKind: 'user_input' };
  }
  if (adkEvent.outputTranscription) {
    const t = adkEvent.outputTranscription.text || '';
    return { summary: `Agent speech: "${t.length > 50 ? t.slice(0, 50) + '...' : t}"`, emoji: '🔊', author, eventKind: 'agent_speech' };
  }
  if (adkEvent.usageMetadata) {
    const u = adkEvent.usageMetadata;
    return { summary: `Token usage: ${u.totalTokenCount || 0}`, emoji: '📊', author, eventKind: 'system' };
  }
  if (adkEvent.content?.parts) {
    const hasText = adkEvent.content.parts.some((p) => p.text);
    const hasAudio = adkEvent.content.parts.some((p) => p.inlineData);
    if (hasAudio) {
      const part = adkEvent.content.parts.find((p) => p.inlineData);
      const size = part?.inlineData?.data ? Math.floor(part.inlineData.data.length * 0.75) : 0;
      return { summary: `Audio (${size.toLocaleString()} B)`, emoji: '🔊', author, isAudio: true, eventKind: 'agent_audio' };
    }
    if (hasText) {
      const textPart = adkEvent.content.parts.find((p) => p.text);
      const text = textPart?.text || '';
      const kind = isThinkingText(text) ? 'agent_thinking' : 'agent_output';
      const emoji = kind === 'agent_thinking' ? '💡' : '💬';
      return { summary: text.length > 60 ? `"${text.slice(0, 60)}..."` : `"${text}"`, emoji, author, eventKind: kind };
    }
  }
  return { summary: 'Event', emoji: '📨', author, eventKind: 'system' };
}

export default function App() {
  const [currentView, setCurrentView] = useState('home');
  const [visiblePanels, setVisiblePanels] = useState({ voice: true, chat: true, console: true, tools: true, graph: false, yutori: true });
  const [panelWidths, setPanelWidths] = useState({ voice: 20, chat: 20, console: 20, tools: 20, graph: 20, yutori: 20 });
  const [proactivity, setProactivity] = useState(true);
  const [affectiveDialog, setAffectiveDialog] = useState(true);
  const [playAgentAudio, setPlayAgentAudio] = useState(true);
  const [showAudio, setShowAudio] = useState(false);
  const [messages, setMessages] = useState([]);
  const [consoleEntries, setConsoleEntries] = useState([]);
  const [inputValue, setInputValue] = useState('');
  const [showSettings, setShowSettings] = useState(false);
  
  const workspaceRef = useRef(null);
  const resizingRef = useRef(null);

  const screenCaptureVideoRef = useRef(null);
  const currentAgentMessageId = useRef(null);
  const currentInputTranscriptionId = useRef(null);
  const currentOutputTranscriptionId = useRef(null);
  const inputTranscriptionFinished = useRef(false);

  const togglePanel = (panel) => {
    setVisiblePanels(prev => ({ ...prev, [panel]: !prev[panel] }));
  };

  // Resize handlers
  const handleResizeStart = (e, leftPanel, rightPanel) => {
    e.preventDefault();
    resizingRef.current = { leftPanel, rightPanel, startX: e.clientX };
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
  };

  useEffect(() => {
    const handleMouseMove = (e) => {
      if (!resizingRef.current || !workspaceRef.current) return;
      
      const { leftPanel, rightPanel, startX } = resizingRef.current;
      const deltaX = e.clientX - startX;
      const workspaceWidth = workspaceRef.current.offsetWidth;
      const deltaPercent = (deltaX / workspaceWidth) * 100;
      
      setPanelWidths(prev => {
        const newLeftWidth = Math.max(10, Math.min(60, prev[leftPanel] + deltaPercent));
        const newRightWidth = Math.max(10, Math.min(60, prev[rightPanel] - deltaPercent));
        
        if (newLeftWidth < 10 || newRightWidth < 10) return prev;
        
        return { ...prev, [leftPanel]: newLeftWidth, [rightPanel]: newRightWidth };
      });
      
      resizingRef.current.startX = e.clientX;
    };

    const handleMouseUp = () => {
      if (resizingRef.current) {
        resizingRef.current = null;
        document.body.style.cursor = '';
        document.body.style.userSelect = '';
      }
    };

    document.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseup', handleMouseUp);
    return () => {
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseup', handleMouseUp);
    };
  }, []);

  const addConsoleEntry = useCallback((type, content, data, emoji, author, isAudio = false, eventKind = null) => {
    setConsoleEntries((prev) => {
      const last = prev[prev.length - 1];
      const contentStr = String(content ?? '');
      if (last && last.type === type && last.eventKind === eventKind && String(last.content ?? '') === contentStr && contentStr.length > 20) {
        return prev;
      }
      return [...prev, { type, content, data, emoji, author, isAudio, eventKind, timestamp: formatTimestamp() }];
    });
  }, []);

  const addMessage = useCallback((msg) => {
    setMessages((prev) => [...prev, { ...msg, id: msg.id || makeId() }]);
  }, []);

  const updateMessage = useCallback((id, updater) => {
    setMessages((prev) => prev.map((m) => (m.id === id ? updater(m) : m)));
  }, []);

  const addSystemMessage = useCallback((text) => {
    addMessage({ type: 'system', text });
  }, [addMessage]);

  const playAgentAudioRef = useRef(null);
  const endAgentAudioRef = useRef(null);

  const ws = useWebSocket(
    proactivity,
    affectiveDialog,
    useCallback(
      (data) => {
        if (data._binary) return;
        const adkEvent = data;
        const author = adkEvent.author || 'system';
        const { summary, emoji, isAudio, eventKind } = getEventSummary(adkEvent);
        const sanitized = sanitizeEventForDisplay(adkEvent);
        const isAudioOnly = adkEvent.content?.parts?.some((p) => p.inlineData) && !adkEvent.content?.parts?.some((p) => p.text);
        if (!isAudioOnly) addConsoleEntry('incoming', summary, sanitized, emoji, author, isAudio, eventKind);
        else if (isAudio) addConsoleEntry('incoming', summary, sanitized, emoji, author, true, eventKind);

        if (adkEvent.turnComplete) {
          currentAgentMessageId.current = null;
          currentOutputTranscriptionId.current = null;
          currentInputTranscriptionId.current = null;
          inputTranscriptionFinished.current = false;
          setMessages((prev) => prev.map((m) => (m.isPartial ? { ...m, isPartial: false } : m)));
          return;
        }

        if (adkEvent.interrupted) {
          endAgentAudioRef.current?.();
          setMessages((prev) => prev.map((m) =>
            m.id === currentAgentMessageId.current || m.id === currentOutputTranscriptionId.current
              ? { ...m, interrupted: true, isPartial: false } : m
          ));
          currentAgentMessageId.current = null;
          currentOutputTranscriptionId.current = null;
          currentInputTranscriptionId.current = null;
          inputTranscriptionFinished.current = false;
          return;
        }

        if (adkEvent.inputTranscription?.text) {
          const text = adkEvent.inputTranscription.text;
          const isFinished = adkEvent.inputTranscription.finished;
          if (inputTranscriptionFinished.current) return;
          if (!currentInputTranscriptionId.current) {
            const id = makeId();
            currentInputTranscriptionId.current = id;
            addMessage({ id, type: 'user', text: cleanCJKSpaces(text), isPartial: !isFinished, isTranscription: true });
          } else {
            setMessages((prev) => prev.map((m) => {
              if (m.id !== currentInputTranscriptionId.current) return m;
              const existing = (m.text || '').replace(/\.\.\.$/, '');
              return { ...m, text: cleanCJKSpaces(isFinished ? text : existing + text), isPartial: !isFinished };
            }));
          }
          if (isFinished) { currentInputTranscriptionId.current = null; inputTranscriptionFinished.current = true; }
        }

        if (adkEvent.outputTranscription?.text) {
          const text = adkEvent.outputTranscription.text;
          const isFinished = adkEvent.outputTranscription.finished;
          if (currentInputTranscriptionId.current && !currentOutputTranscriptionId.current) {
            inputTranscriptionFinished.current = true;
            currentInputTranscriptionId.current = null;
          }
          if (!currentOutputTranscriptionId.current) {
            const id = makeId();
            currentOutputTranscriptionId.current = id;
            addMessage({ id, type: 'agent', text, isPartial: !isFinished, isTranscription: true });
          } else {
            setMessages((prev) => prev.map((m) => {
              if (m.id !== currentOutputTranscriptionId.current) return m;
              const existing = (m.text || '').replace(/\.\.\.$/, '');
              return { ...m, text: isFinished ? text : existing + text, isPartial: !isFinished };
            }));
          }
          if (isFinished) currentOutputTranscriptionId.current = null;
        }

        if (adkEvent.content?.parts) {
          if (currentInputTranscriptionId.current && !currentAgentMessageId.current && !currentOutputTranscriptionId.current) {
            currentInputTranscriptionId.current = null;
            inputTranscriptionFinished.current = true;
          }
          for (const part of adkEvent.content.parts) {
            if (part.inlineData?.mimeType?.startsWith('audio/pcm')) {
              playAgentAudioRef.current?.(part.inlineData.data);
            }
            if (part.text) {
              if (!currentAgentMessageId.current) {
                const incoming = (part.text || '').trim();
                setMessages((prev) => {
                  const last = prev[prev.length - 1];
                  if (last?.type === 'agent' && (last.text || '').trim() === incoming && incoming.length > 20) {
                    currentAgentMessageId.current = last.id;
                    return prev;
                  }
                  const id = makeId();
                  currentAgentMessageId.current = id;
                  return [...prev, { id, type: 'agent', text: part.text, isPartial: true, thinking: isThinkingText(part.text) }];
                });
              } else {
                updateMessage(currentAgentMessageId.current, (m) => {
                  const existing = (m.text || '').replace(/\.\.\.$/, '').trim();
                  const incoming = (part.text || '').trim();
                  if (!incoming || incoming === existing || (existing.endsWith(incoming) && incoming.length > 30)) return m;
                  return { ...m, text: (m.text || '').replace(/\.\.\.$/, '') + part.text, isPartial: true };
                });
              }
            }
          }
        }
      },
      [addConsoleEntry, addMessage, updateMessage]
    ),
    useCallback(() => {
      addSystemMessage('Connected to streaming server');
      addConsoleEntry('incoming', 'WebSocket Connected', null, '🔌', 'system', false, 'system');
    }, [addSystemMessage, addConsoleEntry])
  );

  const { startAudio, stopAudio, isActive: audioActive, playAgentAudio: playPcm, endAgentAudio: endAudio } = useAudio(ws.sendBinary);
  playAgentAudioRef.current = (base64) => { if (playAgentAudio) playPcm(base64); };
  endAgentAudioRef.current = endAudio;

  const sendScreenshot = useCallback((base64, caption = 'Current browser view.') => {
    ws.sendJson({ type: 'screenshot', data: base64, mimeType: 'image/jpeg', caption, url: document.location?.href ?? '', title: document.title ?? '' });
  }, [ws]);
  const { start: startScreenShare, stop: stopScreenShare, isSharing } = useScreenShare(screenCaptureVideoRef, sendScreenshot);

  const handleOptionsChange = useCallback(() => {
    if (ws.readyState === WebSocket.OPEN) {
      addSystemMessage('Reconnecting with updated settings...');
      ws.reconnect();
    }
  }, [ws, addSystemMessage]);

  const handleSendText = useCallback((text) => {
    if (!text?.trim()) return;
    addMessage({ type: 'user', text: text.trim() });
    ws.sendText(text.trim());
    addConsoleEntry('outgoing', `Message: ${text.trim()}`, null, '💬', 'user', false, 'user_message');
  }, [ws, addMessage, addConsoleEntry]);

  const connected = ws.readyState === WebSocket.OPEN;
  const panelOrder = ['voice', 'chat', 'yutori', 'console', 'tools', 'graph'];
  const visiblePanelOrder = panelOrder.filter(p => visiblePanels[p]);

  const renderPanelContent = (panelId) => {
    switch (panelId) {
      case 'voice':
        return (
          <ChatPanel
            messages={messages}
            inputValue={inputValue}
            setInputValue={setInputValue}
            onSendText={handleSendText}
            connected={connected}
          />
        );
      case 'chat':
        return <ChatKitPanel />;
      case 'yutori':
        return <YutoriTasksPanel />;
      case 'console':
        return <ConsolePanel entries={consoleEntries} showAudio={showAudio} setShowAudio={setShowAudio} onClear={() => setConsoleEntries([])} />;
      case 'tools':
        return <ToolsPanel />;
      case 'graph':
        return <GraphPanel />;
      default:
        return null;
    }
  };

  // Calculate widths for visible panels
  const getVisibleWidths = () => {
    const total = visiblePanelOrder.reduce((sum, p) => sum + panelWidths[p], 0);
    return visiblePanelOrder.map(p => (panelWidths[p] / total) * 100);
  };

  const visibleWidths = getVisibleWidths();

  return (
    <div className="app-container">
      <Sidebar
        currentView={currentView}
        setCurrentView={setCurrentView}
        visiblePanels={visiblePanels}
        togglePanel={togglePanel}
        connected={connected}
        showSettings={showSettings}
        setShowSettings={setShowSettings}
        audioActive={audioActive}
        onStartAudio={startAudio}
        onStopAudio={stopAudio}
        isSharing={isSharing}
        onStartShare={startScreenShare}
        onStopShare={stopScreenShare}
      />
      <div className="main-content">
        {currentView === 'home' && <HomePage onStartChat={() => setCurrentView('workspace')} />}
        {currentView === 'workspace' && (
          <div className="workspace" ref={workspaceRef}>
            {visiblePanelOrder.length === 0 && (
              <div className="workspace-empty">
                <div className="workspace-empty-icon">📋</div>
                <div className="workspace-empty-text">No panels visible</div>
                <div className="workspace-empty-hint">Click the icons in the sidebar to show panels</div>
              </div>
            )}
            {visiblePanelOrder.map((panelId, index) => (
              <div key={panelId} className="panel-wrapper" style={{ width: `${visibleWidths[index]}%` }}>
                <div className="workspace-panel">
                  {renderPanelContent(panelId)}
                </div>
                {index < visiblePanelOrder.length - 1 && (
                  <div
                    className="resize-handle"
                    onMouseDown={(e) => handleResizeStart(e, panelId, visiblePanelOrder[index + 1])}
                  />
                )}
              </div>
            ))}
          </div>
        )}
        {showSettings && (
          <SettingsModal
            proactivity={proactivity}
            setProactivity={setProactivity}
            affectiveDialog={affectiveDialog}
            setAffectiveDialog={setAffectiveDialog}
            playAgentAudio={playAgentAudio}
            setPlayAgentAudio={setPlayAgentAudio}
            onOptionsChange={handleOptionsChange}
            onClose={() => setShowSettings(false)}
          />
        )}
      </div>
      <video ref={screenCaptureVideoRef} aria-hidden autoPlay playsInline style={{ display: 'none' }} />
    </div>
  );
}


function Sidebar({ currentView, setCurrentView, visiblePanels, togglePanel, connected, showSettings, setShowSettings, audioActive, onStartAudio, onStopAudio, isSharing, onStartShare, onStopShare }) {
  const navItems = [
    { id: 'home', icon: '🏠', label: 'Home' },
    { id: 'workspace', icon: '⚡', label: 'Workspace' },
  ];
  const panelItems = [
    { id: 'voice', icon: '🎙️', label: 'Voice Agent' },
    { id: 'chat', icon: '💬', label: 'Chat Agent' },
    { id: 'yutori', icon: '🌐', label: 'Yutori Tasks' },
    { id: 'console', icon: '📋', label: 'Console' },
    { id: 'tools', icon: '🔧', label: 'Tools' },
    { id: 'graph', icon: '🕸️', label: 'Graph' },
  ];

  return (
    <aside className="sidebar">
      <div className="sidebar-logo"><div className="sidebar-logo-icon">W</div></div>
      <nav className="sidebar-nav">
        {navItems.map((item) => (
          <button key={item.id} className={`sidebar-item ${currentView === item.id ? 'active' : ''}`} onClick={() => setCurrentView(item.id)} title={item.label}>
            {item.icon}<span className="sidebar-item-tooltip">{item.label}</span>
          </button>
        ))}
        <div className="sidebar-divider" />
        {panelItems.map((item) => (
          <button
            key={item.id}
            className={`sidebar-item ${visiblePanels[item.id] && currentView === 'workspace' ? 'active' : ''}`}
            onClick={() => { if (currentView !== 'workspace') setCurrentView('workspace'); togglePanel(item.id); }}
            title={`${item.label} ${visiblePanels[item.id] ? '(visible)' : '(hidden)'}`}
          >
            {item.icon}<span className="sidebar-item-tooltip">{item.label}</span>
            {visiblePanels[item.id] && currentView === 'workspace' && <span className="sidebar-item-dot" />}
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <div className="sidebar-controls">
          <button
            className={`sidebar-control-btn ${audioActive ? 'active' : ''}`}
            onClick={audioActive ? onStopAudio : onStartAudio}
            disabled={!connected}
            title={audioActive ? 'Stop Audio' : 'Start Audio'}
          >
            {audioActive ? '🔴' : '🎤'}
          </button>
          <button
            className={`sidebar-control-btn ${isSharing ? 'active' : ''}`}
            onClick={isSharing ? onStopShare : onStartShare}
            disabled={!connected}
            title={isSharing ? 'Stop Sharing' : 'Share Screen'}
          >
            {isSharing ? '🟢' : '🖥️'}
          </button>
        </div>
        <div className="sidebar-divider" />
        <button className={`sidebar-item ${showSettings ? 'active' : ''}`} onClick={() => setShowSettings(!showSettings)} title="Settings">
          ⚙️<span className="sidebar-item-tooltip">Settings</span>
        </button>
        <div className={`sidebar-status ${connected ? '' : 'disconnected'}`} title={connected ? 'Connected' : 'Disconnected'}>
          <div className="status-indicator" />
        </div>
      </div>
    </aside>
  );
}

function HomePage({ onStartChat }) {
  const features = [
    { icon: '🌐', title: 'Yutori Browsing', desc: 'Cloud browser automation that navigates websites, extracts data, and completes tasks autonomously.' },
    { icon: '🔬', title: 'Research Tasks', desc: 'Deep multi-source research with comprehensive reports and analysis across the web.' },
    { icon: '🔍', title: 'Tavily Search', desc: 'AI-optimized web search with intelligent filtering and AI-generated answers.' },
    { icon: '📄', title: 'Tavily Extract', desc: 'Extract and parse clean, structured content from any webpage for AI processing.' },
    { icon: '🎭', title: 'Emotion Detection', desc: 'Real-time emotion analysis powered by Modulate Velma-2 that adapts AI responses to your mood.' },
    { icon: '🎙️', title: 'Real-Time Voice', desc: 'Natural voice conversations with streaming responses and live transcription.' },
    { icon: '🧠', title: 'Persistent Memory', desc: 'AI remembers context across sessions for personalized interactions.' },
    { icon: '🖥️', title: 'Screen Sharing', desc: 'Share your screen for visual context and collaborative problem-solving.' },
  ];

  const useCases = [
    { icon: '📊', title: 'Market Research', desc: 'Automate competitive analysis, gather pricing data, and monitor industry trends across multiple sources.' },
    { icon: '💼', title: 'Lead Generation', desc: 'Browse company websites, extract contact info, and build prospect lists automatically.' },
    { icon: '📰', title: 'Content Curation', desc: 'Search, extract, and summarize articles from across the web for newsletters or reports.' },
    { icon: '🛒', title: 'Price Monitoring', desc: 'Track product prices across e-commerce sites and get alerts on changes.' },
    { icon: '🎓', title: 'Academic Research', desc: 'Deep research on topics with multi-source analysis and comprehensive summaries.' },
    { icon: '🤝', title: 'Customer Support', desc: 'Emotion-aware AI that adapts tone and responses based on user sentiment.' },
  ];

  const targetUsers = [
    { icon: '🚀', title: 'Startup Founders', desc: 'Automate research, competitor analysis, and market validation without hiring a team.' },
    { icon: '📈', title: 'Sales Teams', desc: 'Generate leads, research prospects, and prepare for calls with AI-powered insights.' },
    { icon: '✍️', title: 'Content Creators', desc: 'Research topics, extract information, and gather sources for articles and videos.' },
    { icon: '🔬', title: 'Researchers', desc: 'Conduct deep web research with comprehensive analysis and source tracking.' },
    { icon: '💻', title: 'Developers', desc: 'Automate browser testing, scrape documentation, and build AI-powered workflows.' },
    { icon: '📋', title: 'Product Managers', desc: 'Gather user feedback, analyze competitors, and research market opportunities.' },
  ];

  return (
    <div className="home-page">
      <section className="home-hero">
        <div className="home-badge">✨ AI-Powered Workspace</div>
        <h1 className="home-title">Welcome to <span className="home-title-gradient">WebFlow OS</span></h1>
        <p className="home-subtitle">Your intelligent AI workspace with autonomous browsing, deep research, and emotion-aware voice interactions.</p>
        <div className="home-cta">
          <button className="btn-cta btn-cta-primary" onClick={onStartChat}>🎙️ Start Voice Chat</button>
          <button className="btn-cta btn-cta-secondary" onClick={onStartChat}>Explore Features</button>
        </div>
      </section>

      <section className="home-features">
        <div className="features-header">
          <div className="features-label">Core Features</div>
          <h2 className="features-title">Powerful AI capabilities at your fingertips</h2>
        </div>
        <div className="features-grid">
          {features.map((f, i) => (
            <div key={i} className="feature-card">
              <div className="feature-icon">{f.icon}</div>
              <h3 className="feature-title">{f.title}</h3>
              <p className="feature-desc">{f.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="home-use-cases">
        <div className="features-header">
          <div className="features-label">Use Cases</div>
          <h2 className="features-title">What can you build with WebFlow OS?</h2>
        </div>
        <div className="features-grid">
          {useCases.map((u, i) => (
            <div key={i} className="feature-card use-case-card">
              <div className="feature-icon">{u.icon}</div>
              <h3 className="feature-title">{u.title}</h3>
              <p className="feature-desc">{u.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="home-target-users">
        <div className="features-header">
          <div className="features-label">Who Is This For?</div>
          <h2 className="features-title">Built for professionals who value automation</h2>
        </div>
        <div className="features-grid">
          {targetUsers.map((t, i) => (
            <div key={i} className="feature-card target-user-card">
              <div className="feature-icon">{t.icon}</div>
              <h3 className="feature-title">{t.title}</h3>
              <p className="feature-desc">{t.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="home-comparison">
        <div className="comparison-header">
          <h2 className="comparison-title">Why WebFlow OS?</h2>
          <p className="comparison-subtitle">Compare to other AI assistants</p>
        </div>
        <div className="comparison-table">
          <div className="comparison-row comparison-header-row">
            <div className="comparison-cell">Feature</div>
            <div className="comparison-cell highlight">WebFlow OS</div>
            <div className="comparison-cell">ChatGPT</div>
            <div className="comparison-cell">Gemini</div>
          </div>
          {[
            ['Autonomous Browsing', true, false, false],
            ['Deep Research Tasks', true, false, false],
            ['Tavily Search & Extract', true, false, false],
            ['Emotion Detection', true, false, false],
            ['Real-time Voice', true, true, true],
            ['Persistent Memory', true, false, false],
            ['Multi-Agent System', true, false, false],
            ['Screen Share', true, false, true],
            ['Self-Hosted', true, false, false]
          ].map(([f, w, c, g], i) => (
            <div key={i} className="comparison-row">
              <div className="comparison-cell">{f}</div>
              <div className="comparison-cell"><span className={w ? 'check-icon' : 'cross-icon'}>{w ? '✓' : '—'}</span></div>
              <div className="comparison-cell"><span className={c ? 'check-icon' : 'cross-icon'}>{c ? '✓' : '—'}</span></div>
              <div className="comparison-cell"><span className={g ? 'check-icon' : 'cross-icon'}>{g ? '✓' : '—'}</span></div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function SettingsModal({ proactivity, setProactivity, affectiveDialog, setAffectiveDialog, playAgentAudio, setPlayAgentAudio, onOptionsChange, onClose }) {
  const handleChange = (setter, value) => { setter(value); onOptionsChange?.(); };
  return (
    <div className="modal" onClick={onClose}>
      <div className="modal-content" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header"><h3>Settings</h3><button className="close-btn" onClick={onClose}>×</button></div>
        <div className="settings-section">
          <div className="settings-group">
            <span className="settings-label">Voice Agent Options</span>
            <label className="settings-checkbox"><input type="checkbox" checked={proactivity} onChange={(e) => handleChange(setProactivity, e.target.checked)} /><span>Enable Proactivity</span></label>
            <label className="settings-checkbox"><input type="checkbox" checked={affectiveDialog} onChange={(e) => handleChange(setAffectiveDialog, e.target.checked)} /><span>Enable Affective Dialog</span></label>
            <label className="settings-checkbox"><input type="checkbox" checked={playAgentAudio} onChange={(e) => setPlayAgentAudio(e.target.checked)} /><span>Play Agent Audio</span></label>
          </div>
        </div>
        <div className="modal-footer"><button className="btn btn-secondary" onClick={onClose}>Close</button></div>
      </div>
    </div>
  );
}
