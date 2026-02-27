import { useState } from 'react';
import { dedupeContent, formatTimestamp, parseBold } from '../utils/eventUtils';

const EVENT_KIND_LABELS = {
  user_input: 'User input',
  user_message: 'Sent',
  agent_speech: 'Agent speech',
  agent_output: 'Agent output',
  agent_thinking: 'Thinking',
  agent_audio: 'Agent audio',
  system: 'System',
};

function groupEntries(entries, showAudio) {
  const visible = entries.filter((e) => !e.isAudio || showAudio);
  if (visible.length === 0) return [];
  const groups = [];
  let current = { kind: visible[0].eventKind || (visible[0].type === 'outgoing' ? 'user_message' : 'agent_output'), entries: [visible[0]], contentKey: visible[0].content };
  for (let i = 1; i < visible.length; i++) {
    const e = visible[i];
    const kind = e.eventKind || (e.type === 'outgoing' ? 'user_message' : 'agent_output');
    const contentKey = e.content;
    const sameKind = kind === current.kind;
    const sameContent = kind === 'agent_audio' && contentKey === current.contentKey;
    if (sameKind && (sameContent || kind !== 'agent_audio')) {
      current.entries.push(e);
    } else {
      groups.push(current);
      current = { kind, entries: [e], contentKey };
    }
  }
  groups.push(current);
  return groups;
}

export function ConsolePanel({ entries, showAudio, setShowAudio, onClear }) {
  const groups = groupEntries(entries, showAudio);
  
  return (
    <>
      <div className="panel-header">
        <div className="panel-header-left">
          <div>
            <div className="panel-title">Event Console</div>
            <div className="panel-subtitle">Real-time event stream</div>
          </div>
        </div>
        <div className="panel-actions">
          <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: 'var(--text-secondary)', cursor: 'pointer' }}>
            <input type="checkbox" checked={showAudio} onChange={(e) => setShowAudio(e.target.checked)} style={{ accentColor: 'var(--primary)' }} />
            Audio
          </label>
          <button className="btn btn-sm btn-ghost" onClick={onClear}>Clear</button>
        </div>
      </div>
      
      <div className="console-content">
        {groups.length === 0 && (
          <div style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            height: '100%',
            color: 'var(--text-muted)',
            textAlign: 'center',
            padding: '40px'
          }}>
            <div style={{ fontSize: '13px' }}>Events will appear here</div>
          </div>
        )}
        {groups.map((group, idx) => (
          <ConsoleGroup key={idx} group={group} />
        ))}
      </div>
    </>
  );
}

function ConsoleGroup({ group }) {
  const { kind, entries } = group;
  const entry = entries[0];
  const count = entries.length;
  const kindLabel = EVENT_KIND_LABELS[kind] || 'Event';
  const kindClass = `console-entry-${kind.replace(/_/g, '-')}`;
  const [expanded, setExpanded] = useState(false);
  const hasExpand = count > 1 || entry.data;

  return (
    <div
      className={`console-entry ${entry.type} ${kindClass} ${entry.data ? 'expandable' : ''} ${expanded ? 'expanded' : ''}`}
      onClick={hasExpand ? () => setExpanded((e) => !e) : undefined}
      role={hasExpand ? 'button' : undefined}
    >
      <div className="console-entry-header">
        <div className="console-entry-left">
          <span className="console-entry-kind-badge">{kindLabel}</span>
          {count > 1 && <span className="console-entry-count">×{count}</span>}
          {hasExpand && <span style={{ fontSize: '10px', color: 'var(--text-muted)' }}>{expanded ? '▼' : '▶'}</span>}
        </div>
        <span className="console-entry-timestamp">{entry.timestamp || formatTimestamp()}</span>
      </div>
      <div className="console-entry-content">
        {parseBold(dedupeContent(entry.content ?? '')).map((seg, i) =>
          seg.type === 'bold' ? <strong key={i}>{seg.content}</strong> : <span key={i}>{seg.content}</span>
        )}
      </div>
      {expanded && count > 1 && (
        <div className="console-entry-chunks">
          {entries.slice(0, 5).map((e, i) => (
            <span key={i} className="console-entry-chunk-time">{e.timestamp}</span>
          ))}
          {entries.length > 5 && <span style={{ fontSize: '10px', color: 'var(--text-muted)', fontStyle: 'italic' }}>+{entries.length - 5} more</span>}
        </div>
      )}
      {entry.data && (
        <div className={`console-entry-json ${expanded ? '' : 'collapsed'}`}>
          <pre>{JSON.stringify(entry.data, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
