import { useCallback, useEffect, useRef, useState } from 'react';

const NODE_COLORS = {
  Conversation: '#4299E1',
  Message: '#48BB78',
  Entity: '#ED8936',
  Preference: '#9F7AEA',
  Fact: '#F56565',
  ReasoningTrace: '#38B2AC',
  ReasoningStep: '#D69E2E',
  ToolCall: '#805AD5',
  Tool: '#63B3ED',
};

export function GraphPanel() {
  const [graphData, setGraphData] = useState({ nodes: [], relationships: [] });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [selectedNode, setSelectedNode] = useState(null);
  const canvasRef = useRef(null);
  const [nodePositions, setNodePositions] = useState({});
  const [dragging, setDragging] = useState(null);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(0.8);
  const [isPanning, setIsPanning] = useState(false);
  const lastMousePos = useRef({ x: 0, y: 0 });
  const simulationRef = useRef(null);

  const fetchGraph = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch('http://localhost:8000/graph');
      const data = await res.json();
      if (data.error) {
        setError(data.error);
      }
      setGraphData(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  // Initialize positions with force-directed layout
  useEffect(() => {
    if (!graphData.nodes?.length) return;
    
    const canvas = canvasRef.current;
    if (!canvas) return;
    
    const width = canvas.offsetWidth || 600;
    const height = canvas.offsetHeight || 400;
    const centerX = width / 2;
    const centerY = height / 2;
    
    // Initialize positions
    const positions = {};
    graphData.nodes.forEach((node, i) => {
      const angle = (2 * Math.PI * i) / graphData.nodes.length;
      const radius = Math.min(width, height) * 0.35;
      positions[node.id] = {
        x: centerX + radius * Math.cos(angle) + (Math.random() - 0.5) * 50,
        y: centerY + radius * Math.sin(angle) + (Math.random() - 0.5) * 50,
        vx: 0,
        vy: 0,
      };
    });
    
    setNodePositions(positions);
    
    // Run force simulation
    const simulate = () => {
      const newPositions = { ...positions };
      const nodes = graphData.nodes;
      const links = graphData.relationships || [];
      
      // Apply forces
      nodes.forEach(node => {
        const pos = newPositions[node.id];
        if (!pos) return;
        
        // Repulsion from other nodes
        nodes.forEach(other => {
          if (node.id === other.id) return;
          const otherPos = newPositions[other.id];
          if (!otherPos) return;
          
          const dx = pos.x - otherPos.x;
          const dy = pos.y - otherPos.y;
          const dist = Math.sqrt(dx * dx + dy * dy) || 1;
          const force = 800 / (dist * dist);
          
          pos.vx += (dx / dist) * force;
          pos.vy += (dy / dist) * force;
        });
        
        // Center gravity
        pos.vx += (centerX - pos.x) * 0.01;
        pos.vy += (centerY - pos.y) * 0.01;
      });
      
      // Attraction along edges
      links.forEach(link => {
        const source = newPositions[link.startNodeId];
        const target = newPositions[link.endNodeId];
        if (!source || !target) return;
        
        const dx = target.x - source.x;
        const dy = target.y - source.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const force = (dist - 100) * 0.02;
        
        source.vx += (dx / dist) * force;
        source.vy += (dy / dist) * force;
        target.vx -= (dx / dist) * force;
        target.vy -= (dy / dist) * force;
      });
      
      // Apply velocity with damping
      nodes.forEach(node => {
        const pos = newPositions[node.id];
        if (!pos) return;
        pos.x += pos.vx * 0.1;
        pos.y += pos.vy * 0.1;
        pos.vx *= 0.9;
        pos.vy *= 0.9;
      });
      
      setNodePositions({ ...newPositions });
    };
    
    // Run simulation for a few iterations
    let iterations = 0;
    simulationRef.current = setInterval(() => {
      simulate();
      iterations++;
      if (iterations > 100) {
        clearInterval(simulationRef.current);
      }
    }, 30);
    
    return () => {
      if (simulationRef.current) clearInterval(simulationRef.current);
    };
  }, [graphData]);

  useEffect(() => {
    fetchGraph();
    const interval = setInterval(fetchGraph, 15000);
    return () => clearInterval(interval);
  }, [fetchGraph]);

  // Draw graph
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    
    const ctx = canvas.getContext('2d');
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * window.devicePixelRatio;
    canvas.height = rect.height * window.devicePixelRatio;
    ctx.scale(window.devicePixelRatio, window.devicePixelRatio);
    
    ctx.fillStyle = '#f9fafb';
    ctx.fillRect(0, 0, rect.width, rect.height);
    
    ctx.save();
    ctx.translate(pan.x, pan.y);
    ctx.scale(zoom, zoom);
    
    // Draw relationships
    graphData.relationships?.forEach(rel => {
      const start = nodePositions[rel.startNodeId];
      const end = nodePositions[rel.endNodeId];
      if (!start || !end) return;
      
      ctx.strokeStyle = '#e5e7eb';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(start.x, start.y);
      ctx.lineTo(end.x, end.y);
      ctx.stroke();
    });
    
    // Draw nodes
    graphData.nodes?.forEach(node => {
      const pos = nodePositions[node.id];
      if (!pos) return;
      
      const label = node.labels?.[0] || 'Node';
      const color = NODE_COLORS[label] || '#718096';
      const isSelected = selectedNode?.id === node.id;
      const radius = isSelected ? 12 : 8;
      
      // Node shadow
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, radius + 2, 0, 2 * Math.PI);
      ctx.fillStyle = 'rgba(0,0,0,0.1)';
      ctx.fill();
      
      // Node circle
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, radius, 0, 2 * Math.PI);
      ctx.fillStyle = color;
      ctx.fill();
      
      if (isSelected) {
        ctx.strokeStyle = '#111827';
        ctx.lineWidth = 2;
        ctx.stroke();
      }
      
      // Label
      ctx.fillStyle = '#374151';
      ctx.font = '9px Inter, sans-serif';
      ctx.textAlign = 'center';
      const name = node.properties?.name || 
                   node.properties?.display_name ||
                   node.properties?.content?.slice(0, 12) || 
                   node.properties?.session_id?.slice(-8) ||
                   node.properties?.type ||
                   label;
      ctx.fillText(String(name).slice(0, 12), pos.x, pos.y + radius + 10);
    });
    
    ctx.restore();
  }, [graphData, nodePositions, selectedNode, pan, zoom]);

  const getMousePos = (e) => {
    const canvas = canvasRef.current;
    const rect = canvas.getBoundingClientRect();
    return {
      x: (e.clientX - rect.left - pan.x) / zoom,
      y: (e.clientY - rect.top - pan.y) / zoom,
    };
  };

  const handleMouseDown = (e) => {
    const pos = getMousePos(e);
    lastMousePos.current = { x: e.clientX, y: e.clientY };
    
    // Check if clicking on a node
    for (const node of graphData.nodes || []) {
      const nodePos = nodePositions[node.id];
      if (nodePos && Math.hypot(pos.x - nodePos.x, pos.y - nodePos.y) < 15) {
        setDragging(node.id);
        setSelectedNode(node);
        if (simulationRef.current) clearInterval(simulationRef.current);
        return;
      }
    }
    setSelectedNode(null);
    setIsPanning(true);
  };

  const handleMouseMove = (e) => {
    if (dragging) {
      const pos = getMousePos(e);
      setNodePositions(prev => ({
        ...prev,
        [dragging]: { ...prev[dragging], x: pos.x, y: pos.y }
      }));
    } else if (isPanning) {
      const dx = e.clientX - lastMousePos.current.x;
      const dy = e.clientY - lastMousePos.current.y;
      setPan(prev => ({ x: prev.x + dx, y: prev.y + dy }));
      lastMousePos.current = { x: e.clientX, y: e.clientY };
    }
  };

  const handleMouseUp = () => {
    setDragging(null);
    setIsPanning(false);
  };

  const handleWheel = (e) => {
    e.preventDefault();
    const delta = e.deltaY > 0 ? 0.9 : 1.1;
    setZoom(z => Math.max(0.2, Math.min(3, z * delta)));
  };

  const nodeCount = graphData.nodes?.length || 0;
  const relCount = graphData.relationships?.length || 0;

  return (
    <>
      <div className="panel-header">
        <div className="panel-header-left">
          <div>
            <div className="panel-title">Context Graph</div>
            <div className="panel-subtitle">{nodeCount} nodes, {relCount} edges</div>
          </div>
        </div>
        <div className="panel-actions">
          <button className="btn btn-sm btn-ghost" onClick={fetchGraph} disabled={loading}>
            {loading ? '...' : 'Refresh'}
          </button>
        </div>
      </div>
      
      <div className="graph-content">
        {error && <div className="graph-error">{error}</div>}
        
        {nodeCount === 0 && !loading && !error && (
          <div className="graph-empty">
            <div className="empty-text">No graph data yet</div>
            <div className="empty-hint">Chat with the agents to build context</div>
          </div>
        )}
        
        <canvas
          ref={canvasRef}
          className="graph-canvas"
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseUp={handleMouseUp}
          onMouseLeave={handleMouseUp}
          onWheel={handleWheel}
        />
        
        <div className="graph-legend">
          {Object.entries(NODE_COLORS).slice(0, 5).map(([label, color]) => (
            <div key={label} className="legend-item">
              <span className="legend-dot" style={{ background: color }} />
              <span className="legend-label">{label}</span>
            </div>
          ))}
        </div>
        
        {selectedNode && (
          <div className="graph-node-info">
            <div className="node-info-header">
              <span className="node-info-label">{selectedNode.labels?.[0]}</span>
              <button className="close-btn-sm" onClick={() => setSelectedNode(null)}>×</button>
            </div>
            <div className="node-info-props">
              {Object.entries(selectedNode.properties || {}).slice(0, 6).map(([key, value]) => (
                <div key={key} className="node-prop">
                  <span className="prop-key">{key}:</span>
                  <span className="prop-value">{String(value).slice(0, 80)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </>
  );
}
