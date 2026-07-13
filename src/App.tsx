import { useState, useEffect, useRef } from 'react';
import * as api from './api';
import ReactMarkdown from 'react-markdown';
import { 
  Database, Play, Send, Plus, 
  MessageSquare, LayoutTemplate, 
  Table as TableIcon, Network, Command,
  TerminalSquare
} from 'lucide-react';

function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [chats, setChats] = useState<any[]>([]);
  const [selectedChat, setSelectedChat] = useState<any>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [input, setInput] = useState('');
  
  const [showNewChat, setShowNewChat] = useState(false);
  const [newChatMode, setNewChatMode] = useState('design');
  const [dbUri, setDbUri] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  
  const [schema, setSchema] = useState<any>(null);
  const [demoResult, setDemoResult] = useState<any>(null);
  const [artifacts, setArtifacts] = useState<any[]>([]);
  
  const [activePanel, setActivePanel] = useState<'schema' | 'demo'>('schema');
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const token = localStorage.getItem('token');
    if (token) {
      setIsAuthenticated(true);
      fetchChats();
    }
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const fetchChats = async () => {
    try {
      const data = await api.getChats();
      setChats(data);
      if (data.length > 0 && !selectedChat) {
        selectChat(data[0]);
      }
    } catch (e) {
      console.error("Failed to fetch chats", e);
    }
  };

  const selectChat = async (chat: any) => {
    setSelectedChat(chat);
    setDemoResult(null);
    try {
      const data = await api.getChatMessages(chat.id);
      setMessages(data);
      refreshRightPanel(chat.id);
    } catch(e) {
      console.error("Failed to load messages", e);
    }
  };

  const refreshRightPanel = async (chatId: number) => {
    try {
      const s = await api.getSchema(chatId);
      setSchema(s.tables);
      const a = await api.getArtifacts(chatId);
      setArtifacts(a);
    } catch (e) {
      console.error("Error refreshing panel", e);
    }
  }

  const handleLogin = async () => {
    try {
      await api.login();
      setIsAuthenticated(true);
      fetchChats();
    } catch (e) {
      console.error(e);
    }
  };

  const handleCreateChat = async () => {
    setIsProcessing(true);
    try {
      const title = newChatMode === 'design' ? 'New Design Chat' : 'Connect DB Chat';
      const newChat = await api.createChat(title, newChatMode);
      
      if (newChatMode === 'connect' && dbUri) {
        await api.createConnection(newChat.id, dbUri);
      }
      
      setShowNewChat(false);
      setDbUri('');
      await fetchChats();
      selectChat(newChat);
    } catch(e: any) {
      alert("Error creating chat: " + e.message);
    } finally {
      setIsProcessing(false);
    }
  };

  const handleSendMessage = async () => {
    if (!input.trim() || !selectedChat) return;
    const userMsg = input;
    setInput('');
    
    setMessages(prev => [...prev, { id: Date.now(), role: 'user', content: userMsg }]);
    setIsProcessing(true);
    
    try {
      await api.sendMessage(selectedChat.id, userMsg);
      const allMsgs = await api.getChatMessages(selectedChat.id);
      setMessages(allMsgs);
      await refreshRightPanel(selectedChat.id);
    } catch (e) {
      console.error(e);
      alert('Error sending message');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleRunDemo = async (artifactId: number) => {
    setIsProcessing(true);
    setActivePanel('demo');
    try {
      const result = await api.runDemo(artifactId);
      setDemoResult(result);
    } catch (e) {
      setDemoResult({ error: "Failed to run demo" });
    } finally {
      setIsProcessing(false);
    }
  }

  // To easily find the latest artifact for a message
  // In a real app we'd map this perfectly, but here we just find the last artifact
  const getLastArtifact = () => {
    if (artifacts.length > 0) return artifacts[artifacts.length - 1];
    return null;
  }

  return (
    <div className="app-container">
      {!isAuthenticated ? (
        <div className="auth-screen">
          <div className="auth-card glass-panel">
            <Database size={48} color="var(--accent)" style={{marginBottom: 20}} />
            <h1>NetWes AI</h1>
            <p>Design and query databases with natural language</p>
            <button className="btn-primary" onClick={handleLogin} style={{width: '100%', justifyContent: 'center'}}>
              Continue with Google
            </button>
          </div>
        </div>
      ) : (
        <div className="dashboard">
          {/* Sidebar */}
          <aside className="sidebar">
            <div className="sidebar-header">
              <h2 style={{display:'flex', alignItems:'center', gap:8, fontSize: '1.2rem'}}>
                <Database size={20} color="var(--accent)" /> NetWes
              </h2>
              <button className="btn-icon" onClick={() => setShowNewChat(true)}>
                <Plus size={18} />
              </button>
            </div>
            <ul className="chat-list">
              {chats.map(chat => (
                <li 
                  key={chat.id} 
                  className={`chat-item ${selectedChat?.id === chat.id ? 'active' : ''}`}
                  onClick={() => selectChat(chat)}
                >
                  <div className="chat-title">{chat.title}</div>
                  <div className="chat-meta">
                    <span className="badge">{chat.mode}</span>
                    <span>{new Date(chat.created_at).toLocaleDateString()}</span>
                  </div>
                </li>
              ))}
            </ul>
          </aside>
          
          {/* Main Content */}
          <main className="main-content">
            {selectedChat ? (
              <>
                <header className="main-header glass-header">
                  <h3 style={{display:'flex', alignItems:'center', gap:8}}>
                    <MessageSquare size={18} />
                    {selectedChat.title}
                  </h3>
                  <div className="badge">{selectedChat.dialect}</div>
                </header>
                
                <div className="chat-interface">
                  <div className="messages">
                    {messages.length === 0 && (
                      <div className="empty-state">
                        <div className="empty-state-icon">
                          <Command size={32} />
                        </div>
                        <h3>Welcome to NetWes</h3>
                        <p>Describe your database architecture or query in plain English.</p>
                      </div>
                    )}
                    {messages.map((msg, idx) => (
                      <div key={msg.id} className="message">
                        <div className={`avatar ${msg.role === 'user' ? 'user' : 'ai'}`}>
                          {msg.role === 'user' ? 'U' : <TerminalSquare size={20} color="#fff" />}
                        </div>
                        <div className="message-content">
                          <div className="message-header">
                            <span className="message-name">
                              {msg.role === 'user' ? 'You' : 'NetWes Architect'}
                            </span>
                          </div>
                          <ReactMarkdown>{msg.content}</ReactMarkdown>
                          
                          {/* If this is the last message and it's AI, and we have an artifact, show Run Demo button */}
                          {msg.role === 'assistant' && idx === messages.length - 1 && getLastArtifact() && (
                            <div className="message-actions">
                               <button className="btn-secondary" onClick={() => handleRunDemo(getLastArtifact().id)}>
                                 <Play size={14} /> Run SQL Demo
                               </button>
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                    {isProcessing && (
                      <div className="message" style={{opacity: 0.7}}>
                         <div className="avatar ai"><TerminalSquare size={20} color="#fff" /></div>
                         <div className="message-content" style={{display: 'flex', alignItems: 'center'}}>
                           <div className="message-header"><span className="message-name">NetWes Architect</span></div>
                           Thinking...
                         </div>
                      </div>
                    )}
                    <div ref={messagesEndRef} />
                  </div>
                  
                  <div className="input-container">
                    <div className="input-box">
                      <textarea 
                        placeholder={selectedChat.mode === 'design' ? "E.g., Design a schema for an e-commerce platform..." : "Query your database..."}
                        value={input}
                        onChange={e => setInput(e.target.value)}
                        onKeyDown={e => {
                          if (e.key === 'Enter' && !e.shiftKey) {
                            e.preventDefault();
                            handleSendMessage();
                          }
                        }}
                        rows={1}
                      />
                      <div className="input-actions">
                        <button className="btn-primary" onClick={handleSendMessage} disabled={isProcessing} style={{padding: '8px 16px'}}>
                          <Send size={16} />
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </>
            ) : (
              <div className="empty-state">
                <LayoutTemplate size={48} color="var(--text-tertiary)" />
                <h2>No Chat Selected</h2>
                <p>Create a new chat from the sidebar to start designing.</p>
              </div>
            )}
          </main>

          {/* Right Sidebar */}
          {selectedChat && (
            <aside className="right-sidebar">
              <div className="panel-tabs">
                <div 
                  className={`panel-tab ${activePanel === 'schema' ? 'active' : ''}`}
                  onClick={() => setActivePanel('schema')}
                >
                  <Network size={16} style={{marginBottom: 4, display: 'block', margin: '0 auto'}} />
                  Schema View
                </div>
                <div 
                  className={`panel-tab ${activePanel === 'demo' ? 'active' : ''}`}
                  onClick={() => setActivePanel('demo')}
                >
                  <TableIcon size={16} style={{marginBottom: 4, display: 'block', margin: '0 auto'}} />
                  Demo Result
                </div>
              </div>
              
              <div className="panel-content">
                {activePanel === 'schema' && (
                  <div>
                    {!schema || schema.length === 0 ? (
                      <div className="empty-state" style={{padding: 20}}>
                        <p>No schema defined yet. Describe your tables to generate one.</p>
                      </div>
                    ) : (
                      schema.map((table: any, i: number) => (
                        <div key={i} className="table-card">
                          <div className="table-header">
                            <TableIcon size={14} /> {table.name}
                          </div>
                          <ul className="column-list">
                            {table.columns?.map((c: any, j: number) => (
                              <li key={j} className="column-item">
                                <span className="col-name">
                                  {c.name} {table.primary_key?.includes(c.name) && '🔑'}
                                </span>
                                <span className="col-type">{c.type}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))
                    )}
                  </div>
                )}
                
                {activePanel === 'demo' && (
                  <div>
                    {!demoResult ? (
                      <div className="empty-state" style={{padding: 20}}>
                        <p>Click "Run SQL Demo" on an AI response to see execution results here.</p>
                      </div>
                    ) : demoResult.error ? (
                      <div style={{color: 'var(--danger)', padding: 16, background: 'rgba(239, 68, 68, 0.1)', borderRadius: 8}}>
                        <strong>Error:</strong> {demoResult.error}
                      </div>
                    ) : (
                      <div>
                        {demoResult.message && <p style={{color: 'var(--success)', marginBottom: 16}}>{demoResult.message}</p>}
                        {demoResult.rows && demoResult.rows.length > 0 ? (
                          <div className="demo-table-wrapper">
                            <table className="demo-table">
                              <thead>
                                <tr>
                                  {demoResult.columns.map((col: string, i: number) => <th key={i}>{col}</th>)}
                                </tr>
                              </thead>
                              <tbody>
                                {demoResult.rows.map((row: any, i: number) => (
                                  <tr key={i}>
                                    {row.map((cell: any, j: number) => <td key={j}>{String(cell)}</td>)}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        ) : (
                          <p style={{color: 'var(--text-secondary)'}}>{demoResult.rows ? "0 rows returned" : ""}</p>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </aside>
          )}
          
          {showNewChat && (
            <div className="modal-overlay">
              <div className="modal-content glass-panel">
                <h2>Create New Chat</h2>
                
                <div className="form-group">
                  <label>Mode</label>
                  <select value={newChatMode} onChange={e => setNewChatMode(e.target.value)} className="input-field">
                    <option value="design">Design Mode (Create New Schema)</option>
                    <option value="connect">Connect Mode (RAG from Live DB)</option>
                  </select>
                </div>
                
                {newChatMode === 'connect' && (
                  <div className="form-group">
                    <label>Database URI (PostgreSQL)</label>
                    <input 
                      type="text" 
                      className="input-field" 
                      placeholder="postgresql://user:pass@host/db"
                      value={dbUri}
                      onChange={e => setDbUri(e.target.value)}
                    />
                  </div>
                )}
                
                <div className="modal-actions">
                  <button className="btn-ghost" onClick={() => setShowNewChat(false)} disabled={isProcessing}>Cancel</button>
                  <button className="btn-primary" onClick={handleCreateChat} disabled={isProcessing}>
                    {isProcessing ? "Starting..." : "Start Chat"}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default App;
