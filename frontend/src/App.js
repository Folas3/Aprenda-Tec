import { useState, useEffect } from "react";
import "@/App.css";
import axios from "axios";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { Crown, Book, Lightbulb, Star, Trophy, Flame, HelpCircle } from "lucide-react";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

function App() {
  const [gameState, setGameState] = useState(null);
  const [selectedPiece, setSelectedPiece] = useState(null);
  const [validMoves, setValidMoves] = useState([]);
  const [showDifficultyDialog, setShowDifficultyDialog] = useState(true);
  const [showQuestionDialog, setShowQuestionDialog] = useState(false);
  const [currentQuestion, setCurrentQuestion] = useState(null);
  const [selectedAnswer, setSelectedAnswer] = useState(null);
  const [showPromotionDialog, setShowPromotionDialog] = useState(false);
  const [pieceToPromote, setPieceToPromote] = useState(null);
  const [message, setMessage] = useState("");
  const [showVictoryDialog, setShowVictoryDialog] = useState(false);
  const [lampadaPieceId, setLampadaPieceId] = useState(null);
  const [linguasPowerAvailable, setLinguasPowerAvailable] = useState(false);
  const [showTutorialDialog, setShowTutorialDialog] = useState(false);

  // Start new game
  const startGame = async (difficulty) => {
    try {
      const response = await axios.post(`${API}/game/start`, { difficulty });
      setGameState(response.data);
      setShowDifficultyDialog(false);
      setMessage(`Jogo iniciado! Dificuldade: ${difficulty.toUpperCase()}`);
    } catch (error) {
      console.error("Error starting game:", error);
      setMessage("Erro ao iniciar o jogo");
    }
  };

  // Get piece at position
  const getPieceAt = (row, col) => {
    if (!gameState) return null;
    return gameState.pieces.find(p => p.position[0] === row && p.position[1] === col);
  };

  // Calculate valid moves for a piece
  const calculateValidMoves = (piece) => {
    const moves = [];
    const [row, col] = piece.position;

    if (piece.type === "aprendiz") {
      // Aprendiz moves diagonally forward (can capture mestres too)
      const direction = piece.player === 1 ? -1 : 1;
      const possibleMoves = [
        [row + direction, col - 1],
        [row + direction, col + 1]
      ];
      
      possibleMoves.forEach(move => {
        if (move[0] >= 0 && move[0] <= 8 && move[1] >= 0 && move[1] <= 8) {
          moves.push(move);
        }
      });
    } else if (piece.type === "mestre") {
      if (piece.master_type === "ciencia") {
        // Can move up to 2 squares diagonally
        for (let dist = 1; dist <= 2; dist++) {
          [[1, 1], [1, -1], [-1, 1], [-1, -1]].forEach(([dr, dc]) => {
            const newRow = row + dr * dist;
            const newCol = col + dc * dist;
            if (newRow >= 0 && newRow <= 8 && newCol >= 0 && newCol <= 8) {
              moves.push([newRow, newCol]);
            }
          });
        }
      } else if (piece.master_type === "historia") {
        // Can move AND CAPTURE in all 8 directions around (1 square)
        [[-1, -1], [-1, 0], [-1, 1], [0, -1], [0, 1], [1, -1], [1, 0], [1, 1]].forEach(([dr, dc]) => {
          const newRow = row + dr;
          const newCol = col + dc;
          if (newRow >= 0 && newRow <= 8 && newCol >= 0 && newCol <= 8) {
            moves.push([newRow, newCol]);
          }
        });
      } else {
        // Other masters move 1 square diagonally (including backwards)
        [[1, 1], [1, -1], [-1, 1], [-1, -1]].forEach(([dr, dc]) => {
          const newRow = row + dr;
          const newCol = col + dc;
          if (newRow >= 0 && newRow <= 8 && newCol >= 0 && newCol <= 8) {
            moves.push([newRow, newCol]);
          }
        });
      }
    }

    return moves;
  };

  // Handle piece click
  const handlePieceClick = (piece) => {
    if (gameState.game_over) {
      setMessage("O jogo acabou!");
      return;
    }

    if (piece.player !== gameState.current_player) {
      setMessage("Não é seu turno!");
      return;
    }

    // Check if lampada restriction is active
    if (gameState.lampada_piece_id && piece.id !== gameState.lampada_piece_id) {
      setMessage("Você deve mover a peça que caiu na Lâmpada!");
      return;
    }

    setSelectedPiece(piece);
    setValidMoves(calculateValidMoves(piece));
    
    if (gameState.lampada_piece_id) {
      setMessage(`Lâmpada! Mova esta peça novamente!`);
    } else {
      setMessage(`Peça selecionada: ${piece.type === "mestre" ? "Mestre" : "Aprendiz"}`);
    }
  };

  // Handle square click
  const handleSquareClick = async (row, col) => {
    if (!selectedPiece) return;

    // Check if this is a valid move
    const isValid = validMoves.some(m => m[0] === row && m[1] === col);
    if (!isValid) {
      setMessage("Movimento inválido!");
      return;
    }

    try {
      const response = await axios.post(`${API}/game/${gameState.id}/move`, {
        piece_id: selectedPiece.id,
        to_position: [row, col]
      });

      if (response.data.status === "question_required") {
        // Show question dialog
        setCurrentQuestion(response.data.question);
        setShowQuestionDialog(true);
        setSelectedAnswer(null);
        setLinguasPowerAvailable(response.data.linguas_power_available || false);
        // Store if this is a livro question
        if (response.data.special_type === "livro") {
          setMessage("Casa de Livro! Acerte = +1 ponto, Erre = Perde a peça!");
        }
      } else if (response.data.status === "promotion_required") {
        // Show promotion dialog
        setPieceToPromote(response.data.piece_id);
        setShowPromotionDialog(true);
      } else if (response.data.status === "lampada_extra_move") {
        // Lampada: player gets extra move with same piece
        setGameState(response.data.game);
        setMessage(response.data.message);
        
        // Auto-select the same piece for next move
        const lampadaPiece = gameState.pieces.find(p => p.id === response.data.piece_id);
        if (lampadaPiece) {
          setSelectedPiece(lampadaPiece);
          setValidMoves(calculateValidMoves(lampadaPiece));
        }
        
        setLampadaPieceId(response.data.piece_id);
      } else if (response.data.status === "success") {
        // Update game state
        setGameState(response.data.game);
        setSelectedPiece(null);
        setValidMoves([]);
        setLampadaPieceId(null);
        
        if (response.data.special_effect) {
          if (response.data.special_effect.type === "livro") {
            setMessage("Livro! Pergunta bônus!");
          } else if (response.data.special_effect.type === "lampada") {
            setMessage("Lâmpada! Responda para jogar novamente!");
          } else if (response.data.special_effect.type === "estrela") {
            setMessage("Estrela! Você ganhou 1 ponto!");
          }
        } else {
          setMessage("Movimento realizado com sucesso!");
        }

        // Check for victory
        if (response.data.game.game_over) {
          setShowVictoryDialog(true);
        }
      }
    } catch (error) {
      console.error("Error making move:", error);
      setMessage(error.response?.data?.detail || "Erro ao mover peça");
    }
  };

  // Handle answer submission
  const handleAnswerSubmit = async () => {
    if (selectedAnswer === null) {
      setMessage("Selecione uma resposta!");
      return;
    }

    try {
      const response = await axios.post(`${API}/game/${gameState.id}/answer`, {
        answer: selectedAnswer
      });

      setShowQuestionDialog(false);

      if (response.data.correct) {
        if (response.data.status === "promotion_required") {
          setPieceToPromote(response.data.piece_id);
          setShowPromotionDialog(true);
          setMessage("Correto! Sua peça será promovida!");
        } else {
          setGameState(response.data.game);
          // Check if this was a livro response
          if (response.data.message) {
            setMessage(response.data.message);
          } else {
            setMessage("Resposta correta! Captura realizada!");
          }
          
          if (response.data.game.game_over) {
            setShowVictoryDialog(true);
          }
        }
      } else {
        // Update game state
        if (response.data.game) {
          setGameState(response.data.game);
        } else {
          const gameResponse = await axios.get(`${API}/game/${gameState.id}`);
          setGameState(gameResponse.data);
        }
        
        // Set message from response or default
        if (response.data.message) {
          setMessage(response.data.message);
        } else {
          setMessage("Resposta incorreta! A captura falhou.");
        }
        
        // Check if game ended due to losing piece
        if (response.data.game && response.data.game.game_over) {
          setShowVictoryDialog(true);
        }
      }

      setSelectedPiece(null);
      setValidMoves([]);
      setSelectedAnswer(null);
      setLinguasPowerAvailable(false);
      setLampadaPieceId(null); // Clear lampada restriction
    } catch (error) {
      console.error("Error submitting answer:", error);
      setMessage("Erro ao enviar resposta");
    }
  };

  // Handle using Mestre das Línguas power
  const handleUseLinguasPower = async () => {
    try {
      const response = await axios.post(`${API}/game/${gameState.id}/use-linguas-power`);

      setShowQuestionDialog(false);

      if (response.data.status === "promotion_required") {
        setPieceToPromote(response.data.piece_id);
        setShowPromotionDialog(true);
        setMessage(response.data.message);
      } else {
        setGameState(response.data.game);
        setMessage(response.data.message);
        
        if (response.data.game.game_over) {
          setShowVictoryDialog(true);
        }
      }

      setSelectedPiece(null);
      setValidMoves([]);
      setSelectedAnswer(null);
      setLinguasPowerAvailable(false);
      setLampadaPieceId(null); // Clear lampada restriction
    } catch (error) {
      console.error("Error using power:", error);
      setMessage(error.response?.data?.detail || "Erro ao usar poder");
    }
  };

  // Handle promotion
  const handlePromotion = async (masterType) => {
    try {
      const response = await axios.post(`${API}/game/${gameState.id}/promote`, {
        piece_id: pieceToPromote,
        master_type: masterType
      });

      setGameState(response.data.game);
      setShowPromotionDialog(false);
      setPieceToPromote(null);
      setMessage(`Peça promovida a Mestre ${masterType}!`);

      if (response.data.game.game_over) {
        setShowVictoryDialog(true);
      }
    } catch (error) {
      console.error("Error promoting piece:", error);
      setMessage("Erro ao promover peça");
    }
  };

  // Get special square icon
  const getSpecialIcon = (row, col) => {
    if (!gameState) return null;
    const key = `${row},${col}`;
    const specialType = gameState.special_squares[key];
    
    if (specialType === "livro") return <Book className="w-4 h-4 text-blue-600" />;
    if (specialType === "lampada") return <Lightbulb className="w-4 h-4 text-yellow-500" />;
    if (specialType === "estrela") return <Star className="w-4 h-4 text-purple-500" />;
    return null;
  };

  // Get piece display
  const getPieceDisplay = (piece) => {
    const isMestre = piece.type === "mestre";
    const color = piece.player === 1 ? "bg-blue-600 border-blue-800" : "bg-red-600 border-red-800";
    const isLampadaPiece = gameState.lampada_piece_id === piece.id;
    
    return (
      <div
        className={`w-10 h-10 rounded-full ${color} border-4 flex items-center justify-center cursor-pointer hover:scale-110 transition-transform shadow-lg ${isLampadaPiece ? 'animate-pulse ring-4 ring-yellow-400' : ''}`}
        onClick={() => handlePieceClick(piece)}
        data-testid={`piece-${piece.id}`}
      >
        {isMestre && <Crown className="w-5 h-5 text-yellow-300" />}
        {!isMestre && <div className="w-3 h-3 rounded-full bg-white" />}
        {isLampadaPiece && <Lightbulb className="absolute -top-2 -right-2 w-5 h-5 text-yellow-400" />}
      </div>
    );
  };

  if (!gameState) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-amber-50 via-orange-50 to-amber-100 flex items-center justify-center p-4">
        <Dialog open={showDifficultyDialog} onOpenChange={setShowDifficultyDialog}>
          <DialogContent className="sm:max-w-md" data-testid="difficulty-dialog">
            <DialogHeader>
              <DialogTitle className="text-3xl font-bold text-center text-amber-900">
                Guardiões do Conhecimento
              </DialogTitle>
              <DialogDescription className="text-center text-amber-700 mt-2">
                Escolha a dificuldade do jogo
              </DialogDescription>
            </DialogHeader>
            <div className="flex flex-col gap-3 mt-4">
              <Button
                onClick={() => startGame("facil")}
                className="bg-green-600 hover:bg-green-700 text-white py-6 text-lg"
                data-testid="difficulty-facil"
              >
                Fácil
              </Button>
              <Button
                onClick={() => startGame("medio")}
                className="bg-yellow-600 hover:bg-yellow-700 text-white py-6 text-lg"
                data-testid="difficulty-medio"
              >
                Médio
              </Button>
              <Button
                onClick={() => startGame("dificil")}
                className="bg-red-600 hover:bg-red-700 text-white py-6 text-lg"
                data-testid="difficulty-dificil"
              >
                Difícil
              </Button>
            </div>
          </DialogContent>
        </Dialog>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-amber-50 via-orange-50 to-amber-100 p-4">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="text-center mb-6 relative">
          <Button
            onClick={() => setShowTutorialDialog(true)}
            className="absolute right-0 top-0 bg-amber-600 hover:bg-amber-700 text-white"
            data-testid="tutorial-button"
          >
            <HelpCircle className="w-5 h-5 mr-2" />
            Como Jogar
          </Button>
          
          <h1 className="text-4xl md:text-5xl font-bold text-amber-900 mb-2" style={{fontFamily: "'Playfair Display', serif"}}>
            <Flame className="inline w-10 h-10 text-orange-600 mr-2" />
            Guardiões do Conhecimento
          </h1>
          <p className="text-lg text-amber-700">Dificuldade: {gameState.difficulty.toUpperCase()}</p>
        </div>

        {/* Game Info */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
          {/* Player 1 Info */}
          <Card className="p-4 bg-white/90 backdrop-blur border-2 border-blue-300">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-xl font-bold text-blue-700">Jogador 1</h3>
                <p className="text-sm text-gray-600">Peças: {gameState.pieces.filter(p => p.player === 1).length}</p>
              </div>
              <div className="text-3xl font-bold text-blue-700">
                {gameState.player1_points} <Trophy className="inline w-6 h-6" />
              </div>
            </div>
            {gameState.current_player === 1 && (
              <div className="mt-2 bg-blue-100 text-blue-700 px-3 py-1 rounded-full text-center font-semibold">
                Sua vez!
              </div>
            )}
          </Card>

          {/* Message */}
          <Card className="p-4 bg-white/90 backdrop-blur border-2 border-amber-300 flex items-center justify-center">
            <p className="text-center text-amber-900 font-semibold" data-testid="game-message">{message || "Selecione uma peça"}</p>
          </Card>

          {/* Player 2 Info */}
          <Card className="p-4 bg-white/90 backdrop-blur border-2 border-red-300">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-xl font-bold text-red-700">Jogador 2</h3>
                <p className="text-sm text-gray-600">Peças: {gameState.pieces.filter(p => p.player === 2).length}</p>
              </div>
              <div className="text-3xl font-bold text-red-700">
                {gameState.player2_points} <Trophy className="inline w-6 h-6" />
              </div>
            </div>
            {gameState.current_player === 2 && (
              <div className="mt-2 bg-red-100 text-red-700 px-3 py-1 rounded-full text-center font-semibold">
                Sua vez!
              </div>
            )}
          </Card>
        </div>

        {/* Game Board */}
        <div className="flex justify-center">
          <Card className="p-6 bg-white/95 backdrop-blur shadow-2xl">
            <div className="inline-block" data-testid="game-board">
              {[...Array(9)].map((_, row) => (
                <div key={row} className="flex">
                  {[...Array(9)].map((_, col) => {
                    const piece = getPieceAt(row, col);
                    const isValidMove = validMoves.some(m => m[0] === row && m[1] === col);
                    const isLight = (row + col) % 2 === 0;
                    const bgColor = isLight ? "bg-amber-100" : "bg-amber-800";
                    const specialIcon = getSpecialIcon(row, col);

                    return (
                      <div
                        key={col}
                        className={`w-16 h-16 ${bgColor} border border-amber-900 flex items-center justify-center relative cursor-pointer hover:opacity-80 transition-opacity`}
                        onClick={() => handleSquareClick(row, col)}
                        data-testid={`square-${row}-${col}`}
                      >
                        {specialIcon && (
                          <div className="absolute top-1 right-1">
                            {specialIcon}
                          </div>
                        )}
                        {isValidMove && !piece && (
                          <div className="w-4 h-4 rounded-full bg-green-500 opacity-60 animate-pulse" />
                        )}
                        {piece && getPieceDisplay(piece)}
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </Card>
        </div>

        {/* Legend */}
        <div className="mt-6 flex justify-center gap-6 flex-wrap">
          <div className="flex items-center gap-2">
            <Book className="w-5 h-5 text-blue-600" />
            <span className="text-sm text-amber-900">Livro (Pergunta Bônus)</span>
          </div>
          <div className="flex items-center gap-2">
            <Lightbulb className="w-5 h-5 text-yellow-500" />
            <span className="text-sm text-amber-900">Lâmpada (Jogar Novamente)</span>
          </div>
          <div className="flex items-center gap-2">
            <Star className="w-5 h-5 text-purple-500" />
            <span className="text-sm text-amber-900">Estrela (Carta de Sorte)</span>
          </div>
        </div>

        {/* New Game Button */}
        <div className="mt-6 text-center">
          <Button
            onClick={() => {
              setGameState(null);
              setShowDifficultyDialog(true);
            }}
            className="bg-amber-700 hover:bg-amber-800 text-white"
            data-testid="new-game-button"
          >
            Novo Jogo
          </Button>
        </div>
      </div>

      {/* Question Dialog */}
      <Dialog open={showQuestionDialog} onOpenChange={setShowQuestionDialog}>
        <DialogContent className="sm:max-w-lg" data-testid="question-dialog">
          <DialogHeader>
            <DialogTitle className="text-2xl font-bold text-amber-900">Pergunta de Captura</DialogTitle>
            <DialogDescription className="text-amber-700">
              Responda corretamente para capturar a peça!
            </DialogDescription>
          </DialogHeader>
          {currentQuestion && (
            <div className="space-y-4">
              <p className="text-lg font-semibold text-gray-800">{currentQuestion.question}</p>
              <RadioGroup value={selectedAnswer?.toString()} onValueChange={(v) => setSelectedAnswer(parseInt(v))}>
                {currentQuestion.options.map((option, index) => (
                  <div key={index} className="flex items-center space-x-2 p-3 rounded-lg hover:bg-amber-50 border border-amber-200">
                    <RadioGroupItem value={index.toString()} id={`option-${index}`} />
                    <Label htmlFor={`option-${index}`} className="flex-1 cursor-pointer">
                      {option}
                    </Label>
                  </div>
                ))}
              </RadioGroup>
              
              <div className="flex gap-2">
                <Button
                  onClick={handleAnswerSubmit}
                  className="flex-1 bg-blue-600 hover:bg-blue-700 text-white"
                  data-testid="submit-answer-button"
                >
                  Confirmar Resposta
                </Button>
                
                {linguasPowerAvailable && (
                  <Button
                    onClick={handleUseLinguasPower}
                    className="flex-1 bg-purple-600 hover:bg-purple-700 text-white"
                    data-testid="use-linguas-power-button"
                  >
                    💡 Usar Poder (-1 ponto)
                  </Button>
                )}
              </div>
              
              {linguasPowerAvailable && (
                <p className="text-sm text-purple-700 text-center">
                  Mestre das Línguas: Use 1 ponto para responder automaticamente!
                </p>
              )}
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* Promotion Dialog */}
      <Dialog open={showPromotionDialog} onOpenChange={setShowPromotionDialog}>
        <DialogContent className="sm:max-w-lg" data-testid="promotion-dialog">
          <DialogHeader>
            <DialogTitle className="text-2xl font-bold text-amber-900">
              <Crown className="inline w-8 h-8 text-yellow-500 mr-2" />
              Promoção a Mestre!
            </DialogTitle>
            <DialogDescription className="text-amber-700">
              Escolha a especialidade do seu Mestre
            </DialogDescription>
          </DialogHeader>
          <div className="grid grid-cols-2 gap-3">
            <Button
              onClick={() => handlePromotion("matematica")}
              className="bg-purple-600 hover:bg-purple-700 text-white py-6 flex flex-col items-center gap-2"
              data-testid="promotion-matematica"
            >
              <span className="text-2xl">🔢</span>
              <span>Matemática</span>
              <span className="text-xs">+1 ponto bônus</span>
            </Button>
            <Button
              onClick={() => handlePromotion("ciencia")}
              className="bg-green-600 hover:bg-green-700 text-white py-6 flex flex-col items-center gap-2"
              data-testid="promotion-ciencia"
            >
              <span className="text-2xl">🔬</span>
              <span>Ciência</span>
              <span className="text-xs">Move 2 casas</span>
            </Button>
            <Button
              onClick={() => handlePromotion("linguas")}
              className="bg-blue-600 hover:bg-blue-700 text-white py-6 flex flex-col items-center gap-2"
              data-testid="promotion-linguas"
            >
              <span className="text-2xl">📚</span>
              <span>Línguas</span>
              <span className="text-xs">1 resposta grátis</span>
            </Button>
            <Button
              onClick={() => handlePromotion("historia")}
              className="bg-orange-600 hover:bg-orange-700 text-white py-6 flex flex-col items-center gap-2"
              data-testid="promotion-historia"
            >
              <span className="text-2xl">🏛️</span>
              <span>História</span>
              <span className="text-xs">Move todas direções</span>
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Victory Dialog */}
      <Dialog open={showVictoryDialog} onOpenChange={setShowVictoryDialog}>
        <DialogContent className="sm:max-w-md" data-testid="victory-dialog">
          <DialogHeader>
            <DialogTitle className="text-3xl font-bold text-center text-amber-900">
              <Trophy className="inline w-12 h-12 text-yellow-500 mr-2" />
              Vitória!
            </DialogTitle>
          </DialogHeader>
          <div className="text-center space-y-4">
            <p className="text-2xl font-bold text-amber-900">
              Jogador {gameState?.winner} venceu!
            </p>
            <p className="text-lg text-gray-700">
              Placar Final: {gameState?.player1_points} x {gameState?.player2_points}
            </p>
            <Button
              onClick={() => {
                setGameState(null);
                setShowVictoryDialog(false);
                setShowDifficultyDialog(true);
              }}
              className="bg-amber-700 hover:bg-amber-800 text-white"
              data-testid="play-again-button"
            >
              Jogar Novamente
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Tutorial Dialog */}
      <Dialog open={showTutorialDialog} onOpenChange={setShowTutorialDialog}>
        <DialogContent className="sm:max-w-3xl max-h-[80vh] overflow-y-auto" data-testid="tutorial-dialog">
          <DialogHeader>
            <DialogTitle className="text-3xl font-bold text-amber-900 flex items-center gap-2">
              <HelpCircle className="w-8 h-8" />
              Como Jogar - Guardiões do Conhecimento
            </DialogTitle>
          </DialogHeader>
          
          <div className="space-y-6 text-gray-800">
            {/* Objetivo */}
            <section>
              <h3 className="text-xl font-bold text-amber-800 mb-2 flex items-center gap-2">
                <Trophy className="w-6 h-6 text-yellow-600" />
                🎯 Objetivo do Jogo
              </h3>
              <p className="text-gray-700">
                Seja o primeiro a <strong>capturar todas as peças inimigas</strong> OU alcançar <strong>10 pontos de conhecimento</strong>!
              </p>
            </section>

            {/* Peças */}
            <section>
              <h3 className="text-xl font-bold text-amber-800 mb-3">🎮 Peças do Jogo</h3>
              
              <div className="space-y-3">
                <div className="bg-blue-50 p-3 rounded-lg border-2 border-blue-200">
                  <h4 className="font-bold text-blue-800 mb-1">⚪ Aprendizes</h4>
                  <ul className="text-sm text-gray-700 space-y-1 ml-4">
                    <li>• Movem-se <strong>1 casa diagonal</strong> para frente</li>
                    <li>• Podem <strong>capturar qualquer peça</strong> (inclusive Mestres!)</li>
                    <li>• Promoção a Mestre quando: chegam ao fim, respondem 2 perguntas corretas, ou capturam 2 peças</li>
                  </ul>
                </div>

                <div className="bg-purple-50 p-3 rounded-lg border-2 border-purple-200">
                  <h4 className="font-bold text-purple-800 mb-2 flex items-center gap-2">
                    <Crown className="w-5 h-5 text-yellow-500" />
                    Mestres (4 Tipos)
                  </h4>
                  
                  <div className="space-y-2 ml-4">
                    <div className="text-sm">
                      <strong className="text-purple-700">🔢 Mestre da Matemática:</strong>
                      <p className="text-gray-700">• Ganha <strong>+1 ponto bônus</strong> ao responder perguntas corretas (total: 2 pontos)</p>
                    </div>
                    
                    <div className="text-sm">
                      <strong className="text-green-700">🔬 Mestre da Ciência:</strong>
                      <p className="text-gray-700">• Move-se <strong>até 2 casas</strong> diagonalmente</p>
                    </div>
                    
                    <div className="text-sm">
                      <strong className="text-blue-700">📚 Mestre das Línguas:</strong>
                      <p className="text-gray-700">• Pode <strong>gastar 1 ponto</strong> para responder automaticamente correto (uso único)</p>
                    </div>
                    
                    <div className="text-sm">
                      <strong className="text-orange-700">🏛️ Mestre da História:</strong>
                      <p className="text-gray-700">• Move e captura em <strong>todas as 8 direções</strong> ao redor (inclusive laterais!)</p>
                    </div>
                  </div>
                </div>
              </div>
            </section>

            {/* Casas Especiais */}
            <section>
              <h3 className="text-xl font-bold text-amber-800 mb-3">⭐ Casas Especiais</h3>
              <p className="text-sm text-gray-600 mb-3">Novas casas aparecem a cada 2 turnos!</p>
              
              <div className="space-y-2">
                <div className="bg-blue-50 p-3 rounded-lg border-2 border-blue-300 flex items-start gap-3">
                  <Book className="w-6 h-6 text-blue-600 flex-shrink-0 mt-1" />
                  <div>
                    <h4 className="font-bold text-blue-800">📘 Livro - Desafio do Conhecimento</h4>
                    <p className="text-sm text-gray-700">
                      <strong>Pergunta obrigatória!</strong><br/>
                      ✅ Acertar = <strong>+1 ponto</strong><br/>
                      ❌ Errar = <strong>PERDE A PEÇA</strong>
                    </p>
                  </div>
                </div>

                <div className="bg-yellow-50 p-3 rounded-lg border-2 border-yellow-300 flex items-start gap-3">
                  <Lightbulb className="w-6 h-6 text-yellow-600 flex-shrink-0 mt-1" />
                  <div>
                    <h4 className="font-bold text-yellow-800">💡 Lâmpada - Jogada Extra</h4>
                    <p className="text-sm text-gray-700">
                      Jogue <strong>novamente com a mesma peça</strong>!<br/>
                      Só essa peça pode se mover no próximo turno.
                    </p>
                  </div>
                </div>

                <div className="bg-purple-50 p-3 rounded-lg border-2 border-purple-300 flex items-start gap-3">
                  <Star className="w-6 h-6 text-purple-600 flex-shrink-0 mt-1" />
                  <div>
                    <h4 className="font-bold text-purple-800">⭐ Estrela - Carta de Sorte</h4>
                    <p className="text-sm text-gray-700">
                      Ganhe <strong>+1 ponto</strong> imediatamente!
                    </p>
                  </div>
                </div>
              </div>
            </section>

            {/* Como Capturar */}
            <section>
              <h3 className="text-xl font-bold text-amber-800 mb-2">⚔️ Como Capturar</h3>
              <ol className="list-decimal ml-6 space-y-2 text-gray-700">
                <li>Mova sua peça para a posição de uma peça inimiga</li>
                <li>Responda uma <strong>pergunta de conhecimento</strong></li>
                <li><strong>Acertou?</strong> Captura confirmada! <strong>Errou?</strong> Jogada cancelada</li>
                <li>Ganhe <strong>+1 ponto</strong> por captura bem-sucedida</li>
              </ol>
            </section>

            {/* Dicas */}
            <section className="bg-amber-50 p-4 rounded-lg border-2 border-amber-300">
              <h3 className="text-xl font-bold text-amber-800 mb-2">💡 Dicas Estratégicas</h3>
              <ul className="text-sm text-gray-700 space-y-1 ml-4">
                <li>• <strong>Evite casas de Livro</strong> se não tiver certeza da resposta!</li>
                <li>• <strong>Use Lâmpadas</strong> para avançar rapidamente ou escapar de perigo</li>
                <li>• <strong>Mestre das Línguas</strong> é perfeito para situações arriscadas (casa de Livro!)</li>
                <li>• <strong>Mestre da História</strong> pode capturar em todas as direções</li>
                <li>• <strong>Aprendizes podem capturar Mestres</strong> - não subestime suas peças básicas!</li>
              </ul>
            </section>

            <div className="text-center pt-4">
              <Button
                onClick={() => setShowTutorialDialog(false)}
                className="bg-amber-700 hover:bg-amber-800 text-white px-8"
              >
                Entendi! Vamos Jogar! 🎮
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default App;
