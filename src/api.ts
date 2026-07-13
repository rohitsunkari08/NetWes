const BASE_URL = '';

function getHeaders() {
  const token = localStorage.getItem('token');
  return {
    'Content-Type': 'application/json',
    ...(token ? { 'Authorization': `Bearer ${token}` } : {})
  };
}

export async function login(dummyToken: string = "mock_token") {
  const res = await fetch(`${BASE_URL}/api/auth/google`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token: dummyToken })
  });
  if (!res.ok) throw new Error('Login failed');
  const data = await res.json();
  localStorage.setItem('token', data.access_token);
  return data;
}

export async function getChats() {
  const res = await fetch(`${BASE_URL}/api/chats`, {
    headers: getHeaders()
  });
  if (!res.ok) throw new Error('Failed to fetch chats');
  return res.json();
}

export async function getChat(chatId: number) {
  const res = await fetch(`${BASE_URL}/api/chats/${chatId}`, {
    headers: getHeaders()
  });
  if (!res.ok) throw new Error('Failed to fetch chat');
  return res.json();
}

export async function createChat(title: string, mode: string) {
  const res = await fetch(`${BASE_URL}/api/chats`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ title, mode, dialect: 'postgres' })
  });
  if (!res.ok) throw new Error('Failed to create chat');
  return res.json();
}

export async function createConnection(chatId: number, uri: string) {
  const res = await fetch(`${BASE_URL}/api/chats/${chatId}/connections`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ 
      source_type: 'live_readonly', 
      encrypted_credentials: uri 
    })
  });
  if (!res.ok) throw new Error('Failed to create connection');
  return res.json();
}

export async function getChatMessages(chatId: number) {
  const res = await fetch(`${BASE_URL}/api/chats/${chatId}/messages`, {
    headers: getHeaders()
  });
  if (!res.ok) throw new Error('Failed to fetch messages');
  return res.json();
}

export async function sendMessage(chatId: number, content: string) {
  const res = await fetch(`${BASE_URL}/api/chats/${chatId}/messages`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ content })
  });
  if (!res.ok) throw new Error('Failed to send message');
  return res.json();
}

export async function runDemo(artifactId: number) {
  const res = await fetch(`${BASE_URL}/api/artifacts/${artifactId}/run-demo`, {
    method: 'POST',
    headers: getHeaders()
  });
  if (!res.ok) throw new Error('Failed to run demo');
  return res.json();
}

export async function getSchema(chatId: number) {
  const res = await fetch(`${BASE_URL}/api/chats/${chatId}/schema`, {
    headers: getHeaders()
  });
  if (!res.ok) throw new Error('Failed to fetch schema');
  return res.json();
}

export async function getArtifacts(chatId: number) {
  const res = await fetch(`${BASE_URL}/api/chats/${chatId}/artifacts`, {
    headers: getHeaders()
  });
  if (!res.ok) throw new Error('Failed to fetch artifacts');
  return res.json();
}

export async function deleteChat(chatId: number) {
  const res = await fetch(`${BASE_URL}/api/chats/${chatId}`, {
    method: 'DELETE',
    headers: getHeaders()
  });
  if (!res.ok) throw new Error('Failed to delete chat');
  return res.json();
}
