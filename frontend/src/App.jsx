import React, { useState, useEffect, useRef } from 'react';
import './App.css';

// Components
import Sidebar from './components/Sidebar';
import Header from './components/Header';
import ChatArea from './components/chat/ChatArea';
import InventoryUpload from './components/upload/InventoryUpload';
import FichasGrid from './components/fichas/FichasGrid';
import ExpertKnowledge from './components/expert/ExpertKnowledge';
import QuotasLookup from './components/quotas/QuotasLookup';
import ImageModal from './components/common/ImageModal';

// Services
import { chatService } from './services/api';

const ChatApp = () => {
  // State
  const [messages, setMessages] = useState([
    {
      id: 1,
      text: "Hola! no tengo conexion a internet, parece que algo no anda bien, lo siento!! D:",
      sender: 'bot',
      timestamp: new Date()
    }
  ]);
  const [input, setInput] = useState('');
  const [isSidebarOpen, setSidebarOpen] = useState(window.innerWidth > 768);
  const [activeTab, setActiveTab] = useState('chat');
  const [file, setFile] = useState(null);
  const [specFile, setSpecFile] = useState(null);
  const [specName, setSpecName] = useState('');
  const [uploadStatus, setUploadStatus] = useState('');
  const [specUploadStatus, setSpecUploadStatus] = useState('');
  const [knowledge, setKnowledge] = useState([]);
  const [specsList, setSpecsList] = useState([]);
  const [specsMapping, setSpecsMapping] = useState({});
  const [quotasMapping, setQuotasMapping] = useState({});
  const [adminToken, setAdminToken] = useState(() => chatService.getAdminToken());
  const [fichasSearch, setFichasSearch] = useState('');
  const [selectedImage, setSelectedImage] = useState(null);
  const [isBotLoading, setIsBotLoading] = useState(false);

  const chatEndRef = useRef(null);
  const lastMessageRef = useRef(null);
  const prevLoading = useRef(false);
  const touchStartX = useRef(null);
  const touchStartY = useRef(null);

  // Effects
  useEffect(() => {
    const isNowFinished = prevLoading.current && !isBotLoading;

    if (isNowFinished && lastMessageRef.current) {
      // Scroll to the start of the response
      lastMessageRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (messages.length > 0) {
      // Normal scroll to bottom for new messages or loading states
      chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }

    prevLoading.current = isBotLoading;
  }, [messages, activeTab, isBotLoading]);

  useEffect(() => {
    const handleResize = () => {
      setSidebarOpen(window.innerWidth > 768);
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  const loadInitialData = async () => {
    // Helper to fetch without breaking everything
    const safeFetch = async (fn, defaultValue) => {
      try { return await fn(); }
      catch (e) { console.error("Fetch failed", e); return defaultValue; }
    };

    // Fetch all data in parallel for speed
    const [
      knowledgeData,
      specsData,
      mappingData,
      inventoryMeta,
      quotasData
    ] = await Promise.all([
      safeFetch(() => chatService.getKnowledge(), []),
      safeFetch(() => chatService.getSpecsList(), []),
      safeFetch(() => chatService.getSpecsMapping(), {}),
      safeFetch(() => chatService.getInventoryMetadata(), null),
      safeFetch(() => chatService.getQuotas(), {})
    ]);

    setKnowledge(knowledgeData);
    setSpecsList(specsData);
    setSpecsMapping(mappingData);
    setQuotasMapping(quotasData);

    if (inventoryMeta && inventoryMeta.last_update) {
      const rawTs = String(inventoryMeta.last_update).trim();
      const normalizedTs = /[zZ]|[+-]\d{2}:?\d{2}$/.test(rawTs) ? rawTs : `${rawTs}Z`;
      const date = new Date(normalizedTs);
      if (!Number.isNaN(date.getTime())) {
        const dayMonth = date.toLocaleDateString('es-CO', {
          day: 'numeric',
          month: 'long',
          timeZone: 'America/Bogota',
        });
        const timeStr = date.toLocaleTimeString('es-CO', {
          hour: 'numeric',
          minute: '2-digit',
          hour12: true,
          timeZone: 'America/Bogota',
        });
        const dynamicText = `Hola soy Cleo, estoy disponible para ti!, ultimo inventario registrado: ${dayMonth} a las ${timeStr} (hora Colombia).`;
        setMessages(prev => prev.map(m => m.id === 1 ? { ...m, text: dynamicText } : m));
      }
    } else if (knowledgeData || specsData) {
      const dynamicText = `Hola soy Cleo, estoy disponible para ti!`;
      setMessages(prev => prev.map(m => m.id === 1 ? { ...m, text: dynamicText } : m));
    }
  };

  const verifyAndStoreAdminToken = async (token) => {
    const trimmed = String(token || '').trim();
    if (!trimmed) {
      throw new Error('Ingresa un token de administrador.');
    }
    await chatService.verifyAdminToken(trimmed);
    chatService.setAdminToken(trimmed);
    setAdminToken(trimmed);
    return trimmed;
  };

  const clearAdminSession = () => {
    chatService.clearAdminToken();
    setAdminToken('');
  };

  const retryQuotasIfEmpty = async (currentQuotas = quotasMapping) => {
    if (currentQuotas && Object.keys(currentQuotas).length > 0) return currentQuotas;
    try {
      const quotasData = await chatService.getQuotas();
      if (quotasData && Object.keys(quotasData).length > 0) {
        setQuotasMapping(quotasData);
        return quotasData;
      }
    } catch (e) {
      console.error("Quotas retry failed", e);
    }
    return {};
  };

  const refreshData = async () => {
    try {
      const [knowledgeRes, specsRes, mappingRes, quotasRes] = await Promise.allSettled([
        chatService.getKnowledge(),
        chatService.getSpecsList(),
        chatService.getSpecsMapping(),
        chatService.getQuotas()
      ]);

      if (knowledgeRes.status === 'fulfilled') setKnowledge(knowledgeRes.value);
      if (specsRes.status === 'fulfilled') setSpecsList(specsRes.value);
      if (mappingRes.status === 'fulfilled') setSpecsMapping(mappingRes.value);
      if (quotasRes.status === 'fulfilled' && quotasRes.value) {
        setQuotasMapping(quotasRes.value);
      }

      // Force cache-busting for images by incrementing session version
      const currentV = parseInt(sessionStorage.getItem('cleo_mapping_v') || '1');
      sessionStorage.setItem('cleo_mapping_v', (currentV + 1).toString());

    } catch (e) {
      console.error("Error refreshing data", e);
    }
  };

  useEffect(() => {
    loadInitialData();
  }, []);

  const handleTouchStart = (e) => {
    touchStartX.current = e.touches[0].clientX;
    touchStartY.current = e.touches[0].clientY;
  };

  const handleTouchEnd = (e) => {
    if (touchStartX.current === null || touchStartY.current === null) return;

    const touchEndX = e.changedTouches[0].clientX;
    const touchEndY = e.changedTouches[0].clientY;
    const deltaX = touchEndX - touchStartX.current;
    const deltaY = Math.abs(touchEndY - touchStartY.current);

    // Swipe detection (80px horizontal delta, low vertical delta)
    if (deltaX > 80 && deltaY < 60) {
      // Swipe Left to Right (Open) - only if starting from left edge
      if (!isSidebarOpen && touchStartX.current < 50) {
        setSidebarOpen(true);
      }
    } else if (deltaX < -80 && deltaY < 60) {
      // Swipe Right to Left (Close)
      if (isSidebarOpen) {
        setSidebarOpen(false);
      }
    }

    touchStartX.current = null;
    touchStartY.current = null;
  };

  // Handlers
  const handleSend = async () => {
    if (!input.trim()) return;

    const userMessage = { id: Date.now(), text: input, sender: 'user', timestamp: new Date() };
    setMessages(prev => [...prev, userMessage]);
    setInput('');

    const loadingId = Date.now() + 1;
    setIsBotLoading(true);
    setMessages(prev => [...prev, {
      id: loadingId,
      text: "Procesando consulta...",
      sender: 'bot',
      timestamp: new Date(),
      loading: true
    }]);

    try {
      const [data] = await Promise.all([
        chatService.sendMessage(input),
        retryQuotasIfEmpty()
      ]);
      setMessages(prev => prev.map(msg =>
        msg.id === loadingId
          ? { ...msg, text: data.response, loading: false }
          : msg
      ));
    } catch (error) {
      setMessages(prev => prev.map(msg =>
        msg.id === loadingId
          ? { ...msg, text: "Error de conexión con el servidor. Intenta de nuevo.", loading: false }
          : msg
      ));
    } finally {
      setIsBotLoading(false);
    }
  };

  const handleFileUpload = async () => {
    if (!file) return;
    setUploadStatus('Subiendo y procesando con IA... (Esto puede tardar unos segundos)');

    try {
      const data = await chatService.uploadInventory(file);
      setUploadStatus(data.message || '¡Inventario procesado con éxito! Cleo ya tiene los datos actualizados.');
      setFile(null);
      // Refresh metadata and data to show the new date
      const inventoryMeta = await chatService.getInventoryMetadata().catch(() => null);
      if (inventoryMeta && inventoryMeta.last_update) {
        const date = new Date(inventoryMeta.last_update);
        const day = date.getDate();
        const month = date.toLocaleString('es-ES', { month: 'long' });
        const dynamicText = `Hola. Soy Cleo. Tu sistema de inventario está en línea, inventario actualizado al día ${day} de ${month}.`;
        setMessages(prev => prev.map(m => m.id === 1 ? { ...m, text: dynamicText } : m));
      }
      await refreshData();
    } catch (error) {
      setUploadStatus(error.message || 'Error de conexión o tiempo excedido.');
    }
  };

  const handleSpecUpload = async () => {
    if (!specFile || !specName) return;
    setSpecUploadStatus('Subiendo ficha...');

    try {
      // RENAME logic: Create a new file object with the desired name
      const extension = specFile.name.split('.').pop();
      const newFileName = `${specName.trim()}.${extension}`;
      const renamedFile = new File([specFile], newFileName, { type: specFile.type });

      const data = await chatService.uploadSpec(renamedFile);
      setSpecUploadStatus(data.message);
      setSpecFile(null);
      setSpecName(''); // Clear name
      await refreshData();
    } catch (error) {
      if (error.status === 401 || error.status === 403) {
        clearAdminSession();
      }
      setSpecUploadStatus(error.message || 'Error de conexión.');
    }
  };

  const handleViewSpec = (materialId, modelName) => {
    // Priority 1: Use the robust mapping from backend
    const matId = String(materialId);
    let found = specsMapping[matId];

    if (!found) {
      // Priority 2: Match by exact Material ID anywhere in the filename (local fallback)
      found = specsList.find(f => f.includes(matId));
    }

    if (!found && modelName) {
      // Priority 3: Match by model name
      const search = modelName.toLowerCase().replace(/[\s-]/g, '');
      found = specsList.find(filename => {
        const cleanFile = filename.toLowerCase().replace(/[\s-]/g, '').split('(')[0].replace(/\.[^/.]+$/, "");
        return cleanFile.includes(search) || search.includes(cleanFile);
      });
    }

    if (found) {
      if (Array.isArray(found)) {
        setSelectedImage(found.map(f => chatService.getSpecImageUrl(f)));
      } else {
        setSelectedImage(chatService.getSpecImageUrl(found));
      }
    } else if (modelName) {
      const search = modelName.toLowerCase().replace(/[\s-]/g, '');
      const keywords = search.split(/\s+/).filter(k => k.length > 2);
      if (keywords.length > 0) {
        const partialMatch = specsList.find(filename => {
          const f = filename.toLowerCase();
          return keywords.every(k => f.includes(k));
        });
        if (partialMatch) setSelectedImage(chatService.getSpecImageUrl(partialMatch));
      }
    }
  };

  return (
    <div 
      className="app-container"
      onTouchStart={handleTouchStart}
      onTouchEnd={handleTouchEnd}
    >
      {/* Mobile Overlay */}
      <div
        className={`sidebar-overlay ${isSidebarOpen && window.innerWidth <= 768 ? 'active' : ''}`}
        onClick={() => setSidebarOpen(false)}
      />

      <Sidebar
        isSidebarOpen={isSidebarOpen}
        activeTab={activeTab}
        setActiveTab={(tab) => {
          setActiveTab(tab);
          if (window.innerWidth <= 768) setSidebarOpen(false);
        }}
      />

      <main className="main-content">
        <Header
          activeTab={activeTab}
          isSidebarOpen={isSidebarOpen}
          setSidebarOpen={setSidebarOpen}
        />

        <div className="chat-area-container" style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column', minHeight: 0 }}>
          {activeTab === 'chat' && (
            <ChatArea
              messages={messages}
              chatEndRef={chatEndRef}
              lastMessageRef={lastMessageRef}
              input={input}
              setInput={setInput}
              handleSend={handleSend}
              isBotLoading={isBotLoading}
              specsList={specsList}
              specsMapping={specsMapping}
              quotasMapping={quotasMapping}
              onViewSpec={handleViewSpec}
            />
          )}


          {activeTab === 'upload' && (
            <InventoryUpload
              file={file}
              setFile={setFile}
              handleFileUpload={handleFileUpload}
              uploadStatus={uploadStatus}
            />
          )}

          {activeTab === 'fichas' && (
            <FichasGrid
              fichasSearch={fichasSearch}
              setFichasSearch={setFichasSearch}
              specsList={specsList}
              setSelectedImage={setSelectedImage}
            />
          )}

          {activeTab === 'quotas' && (
            <QuotasLookup
              onQuotasLoaded={(data) => {
                if (data && Object.keys(data).length > 0) {
                  setQuotasMapping(data);
                }
              }}
            />
          )}

          {activeTab === 'expert' && (
            <ExpertKnowledge
              specFile={specFile}
              setSpecFile={setSpecFile}
              specName={specName}
              setSpecName={setSpecName}
              handleSpecUpload={handleSpecUpload}
              specUploadStatus={specUploadStatus}
              knowledge={knowledge}
              specsList={specsList}
              refreshData={refreshData}
              adminToken={adminToken}
              onVerifyAdminToken={verifyAndStoreAdminToken}
              onClearAdminToken={clearAdminSession}
            />
          )}
        </div>
      </main>

      <ImageModal
        imageUrl={selectedImage}
        onClose={() => setSelectedImage(null)}
      />
    </div>
  );
};

export default ChatApp;
