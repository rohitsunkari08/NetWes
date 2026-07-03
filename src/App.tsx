import React, { useState } from 'react';

function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  return (
    <div className="app-container">
      {!isAuthenticated ? (
        <div className="auth-screen">
          <div className="auth-card glass-panel">
            <h1>NL2SQL Platform</h1>
            <p>Design databases instantly with AI</p>
            <button className="btn-primary" onClick={() => setIsAuthenticated(true)}>
              Sign In
            </button>
          </div>
        </div>
      ) : (
        <div className="dashboard">
          <aside className="sidebar glass-panel">
            <div className="sidebar-header">
              <h2>Chats</h2>
              <button className="btn-ghost">+</button>
            </div>
            <ul className="chat-list">
              <li className="active">E-commerce Schema</li>
              <li>Blog System</li>
            </ul>
          </aside>
          
          <main className="main-content">
            <header className="main-header glass-panel">
              <h3>E-commerce Schema</h3>
              <div className="header-actions">
                <button className="btn-secondary">View Schema</button>
              </div>
            </header>
            
            <div className="chat-interface">
              <div className="messages">
                <div className="message assistant">
                  <p>I've created the initial schema with <b>users</b> and <b>orders</b> tables.</p>
                  <div className="code-block">
                    <pre>
                      <code>
{`CREATE TABLE users (
  id SERIAL PRIMARY KEY,
  email VARCHAR(255) UNIQUE NOT NULL
);`}
                      </code>
                    </pre>
                    <button className="btn-copy">Copy</button>
                  </div>
                </div>
              </div>
              
              <div className="input-area glass-panel">
                <input type="text" placeholder="Describe a feature to add (e.g. 'Add product reviews')" />
                <button className="btn-primary">Send</button>
              </div>
            </div>
          </main>
        </div>
      )}
    </div>
  );
}

export default App;
