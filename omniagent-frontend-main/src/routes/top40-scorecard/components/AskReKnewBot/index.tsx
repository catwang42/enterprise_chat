import React, { useState } from 'react';
import BotIcon from './BotIcon';
import ChatPanel from './ChatPanel';
import { PageContext } from '../../services/topxChatService';

interface AskReKnewBotProps {
  pageContext: PageContext;
}

const AskReKnewBot: React.FC<AskReKnewBotProps> = ({ pageContext }) => {
  const [isOpen, setIsOpen] = useState(false);

  const handleOpen = () => {
    setIsOpen(true);
  };

  const handleClose = () => {
    setIsOpen(false);
  };

  return (
    <>
      {!isOpen && <BotIcon onClick={handleOpen} />}
      {/* Keep ChatPanel mounted so message history survives open/close cycles */}
      <div style={{ display: isOpen ? 'block' : 'none' }}>
        <ChatPanel pageContext={pageContext} onClose={handleClose} />
      </div>
    </>
  );
};

export default AskReKnewBot;
