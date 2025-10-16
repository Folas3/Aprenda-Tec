from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Literal
import uuid
from datetime import datetime, timezone
import random


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# ==================== Models ====================

class Piece(BaseModel):
    id: str
    player: int  # 1 or 2
    type: Literal["aprendiz", "mestre"]
    master_type: Optional[Literal["matematica", "ciencia", "linguas", "historia"]] = None
    position: List[int]  # [row, col]
    questions_answered: int = 0
    captures: int = 0
    used_power: bool = False  # For Mestre das Línguas

class GameState(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    board: List[List[Optional[Dict]]] = Field(default_factory=list)  # 9x9 board
    pieces: List[Piece] = Field(default_factory=list)
    current_player: int = 1
    player1_points: int = 0
    player2_points: int = 0
    difficulty: Literal["facil", "medio", "dificil"] = "medio"
    special_squares: Dict[str, str] = Field(default_factory=dict)  # "row,col": "type"
    pending_capture: Optional[Dict] = None  # Stores move waiting for question answer
    game_over: bool = False
    winner: Optional[int] = None
    turn_count: int = 0  # Track turns for special squares
    lampada_piece_id: Optional[str] = None  # Piece that must move again after landing on lampada
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Question(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    category: Literal["matematica", "ciencias", "linguagens", "historia"]
    difficulty: Literal["facil", "medio", "dificil"]
    question: str
    options: List[str]
    correct_answer: int  # Index of correct option

class NewGameRequest(BaseModel):
    difficulty: Literal["facil", "medio", "dificil"] = "medio"

class MoveRequest(BaseModel):
    piece_id: str
    to_position: List[int]

class AnswerRequest(BaseModel):
    answer: int

class PromotionRequest(BaseModel):
    piece_id: str
    master_type: Literal["matematica", "ciencia", "linguas", "historia"]

class QuestionCreate(BaseModel):
    category: Literal["matematica", "ciencias", "linguagens", "historia"]
    difficulty: Literal["facil", "medio", "dificil"]
    question: str
    options: List[str]
    correct_answer: int


# ==================== Question Bank ====================

DEFAULT_QUESTIONS = [
    # Matemática - Fácil
    {"category": "matematica", "difficulty": "facil", "question": "Quanto é 5 + 3?", "options": ["6", "7", "8", "9"], "correct_answer": 2},
    {"category": "matematica", "difficulty": "facil", "question": "Quanto é 10 - 4?", "options": ["5", "6", "7", "8"], "correct_answer": 1},
    {"category": "matematica", "difficulty": "facil", "question": "Quanto é 7 + 2?", "options": ["8", "9", "10", "11"], "correct_answer": 1},
    {"category": "matematica", "difficulty": "facil", "question": "Quanto é 12 - 5?", "options": ["6", "7", "8", "9"], "correct_answer": 1},
    
    # Matemática - Médio
    {"category": "matematica", "difficulty": "medio", "question": "Quanto é 6 × 4?", "options": ["20", "22", "24", "26"], "correct_answer": 2},
    {"category": "matematica", "difficulty": "medio", "question": "Quanto é 45 ÷ 5?", "options": ["7", "8", "9", "10"], "correct_answer": 2},
    {"category": "matematica", "difficulty": "medio", "question": "Quanto é 8 × 7?", "options": ["54", "56", "58", "60"], "correct_answer": 1},
    {"category": "matematica", "difficulty": "medio", "question": "Quanto é 72 ÷ 8?", "options": ["7", "8", "9", "10"], "correct_answer": 2},
    
    # Matemática - Difícil
    {"category": "matematica", "difficulty": "dificil", "question": "Quanto é 5²?", "options": ["10", "15", "20", "25"], "correct_answer": 3},
    {"category": "matematica", "difficulty": "dificil", "question": "Quanto é √64?", "options": ["6", "7", "8", "9"], "correct_answer": 2},
    {"category": "matematica", "difficulty": "dificil", "question": "Quanto é 3³?", "options": ["9", "18", "27", "36"], "correct_answer": 2},
    {"category": "matematica", "difficulty": "dificil", "question": "Quanto é √144?", "options": ["10", "11", "12", "13"], "correct_answer": 2},
    
    # Ciências - Fácil
    {"category": "ciencias", "difficulty": "facil", "question": "Qual é o planeta mais próximo do Sol?", "options": ["Vênus", "Terra", "Mercúrio", "Marte"], "correct_answer": 2},
    {"category": "ciencias", "difficulty": "facil", "question": "Quantos ossos tem o corpo humano adulto?", "options": ["106", "206", "306", "406"], "correct_answer": 1},
    {"category": "ciencias", "difficulty": "facil", "question": "Qual o gás que as plantas liberam?", "options": ["Oxigênio", "Nitrogênio", "Carbono", "Hidrogênio"], "correct_answer": 0},
    {"category": "ciencias", "difficulty": "facil", "question": "Qual o maior órgão do corpo humano?", "options": ["Fígado", "Cérebro", "Pele", "Coração"], "correct_answer": 2},
    
    # Ciências - Médio
    {"category": "ciencias", "difficulty": "medio", "question": "O que é fotossíntese?", "options": ["Respiração das plantas", "Processo de produção de alimento pelas plantas", "Reprodução das plantas", "Crescimento das raízes"], "correct_answer": 1},
    {"category": "ciencias", "difficulty": "medio", "question": "Qual é a fórmula da água?", "options": ["H2O", "CO2", "O2", "H2O2"], "correct_answer": 0},
    {"category": "ciencias", "difficulty": "medio", "question": "Quantos cromossomos tem uma célula humana?", "options": ["23", "46", "92", "12"], "correct_answer": 1},
    {"category": "ciencias", "difficulty": "medio", "question": "O que é a clorofila?", "options": ["Pigmento verde das plantas", "Tipo de célula", "Vitamina", "Hormônio"], "correct_answer": 0},
    
    # Ciências - Difícil
    {"category": "ciencias", "difficulty": "dificil", "question": "Qual é a velocidade da luz no vácuo?", "options": ["300.000 km/s", "150.000 km/s", "450.000 km/s", "600.000 km/s"], "correct_answer": 0},
    {"category": "ciencias", "difficulty": "dificil", "question": "O que é mitocôndria?", "options": ["Núcleo celular", "Organela que produz energia", "Membrana celular", "Cromossomo"], "correct_answer": 1},
    {"category": "ciencias", "difficulty": "dificil", "question": "Qual é a unidade de medida da força?", "options": ["Joule", "Newton", "Watt", "Pascal"], "correct_answer": 1},
    {"category": "ciencias", "difficulty": "dificil", "question": "O que é osmose?", "options": ["Difusão de água", "Respiração celular", "Divisão celular", "Síntese proteica"], "correct_answer": 0},
    
    # Linguagens - Fácil
    {"category": "linguagens", "difficulty": "facil", "question": "Qual a forma correta: 'Mais' ou 'Mas'?", "options": ["Sempre 'Mais'", "Sempre 'Mas'", "Depende do contexto", "São iguais"], "correct_answer": 2},
    {"category": "linguagens", "difficulty": "facil", "question": "Quantas vogais tem o alfabeto português?", "options": ["3", "4", "5", "6"], "correct_answer": 2},
    {"category": "linguagens", "difficulty": "facil", "question": "Qual é o plural de 'pão'?", "options": ["Pãos", "Pães", "Pães", "Pãoes"], "correct_answer": 1},
    {"category": "linguagens", "difficulty": "facil", "question": "'Casa' é um:", "options": ["Verbo", "Adjetivo", "Substantivo", "Advérbio"], "correct_answer": 2},
    
    # Linguagens - Médio
    {"category": "linguagens", "difficulty": "medio", "question": "Qual o sinônimo de 'feliz'?", "options": ["Triste", "Contente", "Bravo", "Cansado"], "correct_answer": 1},
    {"category": "linguagens", "difficulty": "medio", "question": "How do you say 'cachorro' in English?", "options": ["Cat", "Dog", "Bird", "Fish"], "correct_answer": 1},
    {"category": "linguagens", "difficulty": "medio", "question": "Qual é o antônimo de 'quente'?", "options": ["Gelado", "Frio", "Morno", "Congelado"], "correct_answer": 1},
    {"category": "linguagens", "difficulty": "medio", "question": "What is the English translation of 'livro'?", "options": ["Book", "Notebook", "Paper", "Pen"], "correct_answer": 0},
    
    # Linguagens - Difícil
    {"category": "linguagens", "difficulty": "dificil", "question": "Qual figura de linguagem: 'Seus olhos eram dois brilhantes'?", "options": ["Metáfora", "Metonímia", "Hipérbole", "Eufemismo"], "correct_answer": 0},
    {"category": "linguagens", "difficulty": "dificil", "question": "Qual o significado de 'serendipity' em inglês?", "options": ["Tristeza", "Descoberta feliz por acaso", "Desespero", "Confusão"], "correct_answer": 1},
    {"category": "linguagens", "difficulty": "dificil", "question": "Qual a função sintática do sujeito?", "options": ["Praticar a ação", "Receber a ação", "Complementar o verbo", "Indicar circunstância"], "correct_answer": 0},
    {"category": "linguagens", "difficulty": "dificil", "question": "What is a 'paradox'?", "options": ["A type of poem", "A contradictory statement", "A novel genre", "A grammatical error"], "correct_answer": 1},
    
    # História - Fácil
    {"category": "historia", "difficulty": "facil", "question": "Quem descobriu o Brasil?", "options": ["Cristóvão Colombo", "Pedro Álvares Cabral", "Vasco da Gama", "Fernando de Magalhães"], "correct_answer": 1},
    {"category": "historia", "difficulty": "facil", "question": "Em que ano o Brasil foi descoberto?", "options": ["1492", "1500", "1600", "1822"], "correct_answer": 1},
    {"category": "historia", "difficulty": "facil", "question": "Qual é a capital do Brasil?", "options": ["São Paulo", "Rio de Janeiro", "Brasília", "Salvador"], "correct_answer": 2},
    {"category": "historia", "difficulty": "facil", "question": "Quantos continentes existem?", "options": ["5", "6", "7", "8"], "correct_answer": 2},
    
    # História - Médio
    {"category": "historia", "difficulty": "medio", "question": "Quando foi proclamada a independência do Brasil?", "options": ["1500", "1822", "1889", "1930"], "correct_answer": 1},
    {"category": "historia", "difficulty": "medio", "question": "Qual foi o primeiro presidente do Brasil?", "options": ["Dom Pedro I", "Getúlio Vargas", "Marechal Deodoro da Fonseca", "Juscelino Kubitschek"], "correct_answer": 2},
    {"category": "historia", "difficulty": "medio", "question": "Qual o maior rio do mundo?", "options": ["Rio Nilo", "Rio Amazonas", "Rio Mississipi", "Rio Yangtzé"], "correct_answer": 1},
    {"category": "historia", "difficulty": "medio", "question": "Em que continente fica o Egito?", "options": ["Ásia", "Europa", "África", "América"], "correct_answer": 2},
    
    # História - Difícil
    {"category": "historia", "difficulty": "dificil", "question": "Quem foi o líder da Revolução Francesa?", "options": ["Napoleão Bonaparte", "Luís XVI", "Robespierre", "Voltaire"], "correct_answer": 2},
    {"category": "historia", "difficulty": "dificil", "question": "Em que ano caiu o Muro de Berlim?", "options": ["1985", "1987", "1989", "1991"], "correct_answer": 2},
    {"category": "historia", "difficulty": "dificil", "question": "O que foi a Guerra Fria?", "options": ["Guerra na Antártida", "Conflito ideológico EUA x URSS", "Guerra no inverno", "Conflito comercial"], "correct_answer": 1},
    {"category": "historia", "difficulty": "dificil", "question": "Qual filósofo disse 'Penso, logo existo'?", "options": ["Platão", "Aristóteles", "René Descartes", "Sócrates"], "correct_answer": 2},
]


# ==================== Helper Functions ====================

def initialize_board() -> List[List[Optional[Dict]]]:
    """Initialize 9x9 board"""
    return [[None for _ in range(9)] for _ in range(9)]

def initialize_pieces() -> List[Piece]:
    """Initialize 9 pieces for each player - all in second row"""
    pieces = []
    
    # Player 1 pieces (bottom, row 7 - segunda fileira de baixo)
    positions_p1 = [
        [7, 0], [7, 1], [7, 2], [7, 3], [7, 4],
        [7, 5], [7, 6], [7, 7], [7, 8]
    ]
    for i, pos in enumerate(positions_p1):
        pieces.append(Piece(
            id=f"p1_{i}",
            player=1,
            type="aprendiz",
            position=pos
        ))
    
    # Player 2 pieces (top, row 1 - segunda fileira de cima)
    positions_p2 = [
        [1, 0], [1, 1], [1, 2], [1, 3], [1, 4],
        [1, 5], [1, 6], [1, 7], [1, 8]
    ]
    for i, pos in enumerate(positions_p2):
        pieces.append(Piece(
            id=f"p2_{i}",
            player=2,
            type="aprendiz",
            position=pos
        ))
    
    return pieces

def generate_special_squares(existing_pieces: List[Piece]) -> Dict[str, str]:
    """Generate random special squares on the board, avoiding pieces"""
    special_types = ["livro", "lampada", "estrela"]
    special_squares = {}
    
    # Get occupied positions
    occupied = {f"{p.position[0]},{p.position[1]}" for p in existing_pieces}
    
    # Place 2-3 special squares randomly
    attempts = 0
    max_attempts = 50
    target_count = random.randint(2, 3)
    
    while len(special_squares) < target_count and attempts < max_attempts:
        special_type = random.choice(special_types)
        row = random.randint(2, 6)  # Middle rows, avoiding start positions
        col = random.randint(0, 8)
        key = f"{row},{col}"
        
        if key not in special_squares and key not in occupied:
            special_squares[key] = special_type
        
        attempts += 1
    
    return special_squares

def is_valid_move(piece: Piece, to_pos: List[int], pieces: List[Piece]) -> tuple[bool, Optional[str]]:
    """Check if a move is valid"""
    from_pos = piece.position
    row_diff = to_pos[0] - from_pos[0]
    col_diff = to_pos[1] - from_pos[1]
    
    # Check if destination is within bounds
    if to_pos[0] < 0 or to_pos[0] > 8 or to_pos[1] < 0 or to_pos[1] > 8:
        return False, "Posição fora do tabuleiro"
    
    # Special handling for Mestre da História - can move/capture in all 8 directions around
    if piece.type == "mestre" and piece.master_type == "historia":
        # Check if move is to adjacent square (1 square in any direction)
        if abs(row_diff) <= 1 and abs(col_diff) <= 1 and (row_diff != 0 or col_diff != 0):
            # Check if there's a piece in the destination
            for p in pieces:
                if p.position == to_pos:
                    if p.player == piece.player:
                        return False, "Não pode capturar peça própria"
                    # Enemy piece - capture attempt (needs question)
                    return True, "capture"
            return True, "move"
        else:
            return False, "Mestre da História move 1 casa em qualquer direção"
    
    # For other pieces, movement must be diagonal
    if abs(row_diff) != abs(col_diff):
        return False, "Movimento deve ser diagonal"
    
    # Check direction based on piece type
    if piece.type == "aprendiz":
        # Player 1 moves up (negative), Player 2 moves down (positive)
        if piece.player == 1 and row_diff >= 0:
            return False, "Aprendizes só podem se mover para frente"
        if piece.player == 2 and row_diff <= 0:
            return False, "Aprendizes só podem se mover para frente"
        
        # Aprendizes move 1 square (can capture any piece including mestres)
        if abs(row_diff) != 1:
            return False, "Aprendizes movem apenas 1 casa"
    
    elif piece.type == "mestre":
        # Mestres can move diagonally forward and backward
        if piece.master_type == "ciencia":
            # Can move up to 2 squares
            if abs(row_diff) > 2:
                return False, "Mestre da Ciência move até 2 casas"
        else:
            # Other masters move 1 square diagonally
            if abs(row_diff) != 1:
                return False, "Mestres movem 1 casa diagonalmente"
    
    # Check if there's a piece in the destination
    for p in pieces:
        if p.position == to_pos:
            if p.player == piece.player:
                return False, "Não pode capturar peça própria"
            # Enemy piece - capture attempt (needs question) - Aprendizes podem capturar Mestres
            return True, "capture"
    
    # Check path is clear (for multi-square moves)
    if abs(row_diff) > 1:
        step_row = 1 if row_diff > 0 else -1
        step_col = 1 if col_diff > 0 else -1
        current_row, current_col = from_pos[0] + step_row, from_pos[1] + step_col
        
        while current_row != to_pos[0]:
            if any(p.position == [current_row, current_col] for p in pieces):
                return False, "Caminho bloqueado"
            current_row += step_row
            current_col += step_col
    
    return True, "move"

def check_promotion(piece: Piece) -> bool:
    """Check if piece should be promoted"""
    if piece.type == "mestre":
        return False
    
    # Reached end of board
    if piece.player == 1 and piece.position[0] == 0:
        return True
    if piece.player == 2 and piece.position[0] == 8:
        return True
    
    # 2 questions answered correctly
    if piece.questions_answered >= 2:
        return True
    
    # 2 aprendizes captured or 1 mestre captured
    if piece.captures >= 2:
        return True
    
    return False

def check_victory(game: GameState) -> tuple[bool, Optional[int]]:
    """Check if game has a winner"""
    p1_pieces = [p for p in game.pieces if p.player == 1]
    p2_pieces = [p for p in game.pieces if p.player == 2]
    
    # No pieces left
    if len(p1_pieces) == 0:
        return True, 2
    if len(p2_pieces) == 0:
        return True, 1
    
    # 10 points reached
    if game.player1_points >= 10:
        return True, 1
    if game.player2_points >= 10:
        return True, 2
    
    return False, None


# ==================== API Routes ====================

@api_router.post("/game/start", response_model=GameState)
async def start_game(request: NewGameRequest):
    """Start a new game"""
    pieces = initialize_pieces()
    
    game = GameState(
        board=initialize_board(),
        pieces=pieces,
        difficulty=request.difficulty,
        special_squares=generate_special_squares(pieces),
        turn_count=0
    )
    
    # Save to database
    game_dict = game.model_dump()
    game_dict['created_at'] = game_dict['created_at'].isoformat()
    await db.games.insert_one(game_dict)
    
    return game

@api_router.get("/game/{game_id}", response_model=GameState)
async def get_game(game_id: str):
    """Get game state"""
    game = await db.games.find_one({"id": game_id}, {"_id": 0})
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    if isinstance(game['created_at'], str):
        game['created_at'] = datetime.fromisoformat(game['created_at'])
    
    return GameState(**game)

@api_router.post("/game/{game_id}/move")
async def make_move(game_id: str, request: MoveRequest):
    """Attempt to move a piece"""
    game = await db.games.find_one({"id": game_id}, {"_id": 0})
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    game_state = GameState(**game)
    
    if game_state.game_over:
        raise HTTPException(status_code=400, detail="Game is over")
    
    # Find the piece
    piece = next((p for p in game_state.pieces if p.id == request.piece_id), None)
    if not piece:
        raise HTTPException(status_code=404, detail="Piece not found")
    
    # Check if it's the player's turn
    if piece.player != game_state.current_player:
        raise HTTPException(status_code=400, detail="Not your turn")
    
    # Check if lampada restriction is active (must move specific piece)
    if game_state.lampada_piece_id:
        if piece.id != game_state.lampada_piece_id:
            raise HTTPException(status_code=400, detail="Você deve mover a peça que caiu na Lâmpada!")
    
    # Validate move
    valid, move_type = is_valid_move(piece, request.to_position, game_state.pieces)
    if not valid:
        raise HTTPException(status_code=400, detail=move_type)
    
    if move_type == "capture":
        # Need to answer question first
        target_piece = next((p for p in game_state.pieces if p.position == request.to_position), None)
        
        # Determine question category based on target piece type
        if target_piece.type == "mestre":
            category = target_piece.master_type
        else:
            # Random category for aprendiz
            category = random.choice(["matematica", "ciencias", "linguagens", "historia"])
        
        # Get a question
        questions = [q for q in DEFAULT_QUESTIONS if q["category"] == category and q["difficulty"] == game_state.difficulty]
        if not questions:
            questions = [q for q in DEFAULT_QUESTIONS if q["category"] == category]
        
        question = random.choice(questions)
        
        # Store pending capture
        game_state.pending_capture = {
            "piece_id": piece.id,
            "target_piece_id": target_piece.id,
            "from_position": piece.position,
            "to_position": request.to_position,
            "question": question
        }
        
        # Check if player has Mestre das Línguas power available
        linguas_power_available = False
        current_player_points = game_state.player1_points if game_state.current_player == 1 else game_state.player2_points
        
        for p in game_state.pieces:
            if (p.player == game_state.current_player and 
                p.type == "mestre" and 
                p.master_type == "linguas" and 
                not p.used_power and
                current_player_points >= 1):
                linguas_power_available = True
                break
        
        # Update game state
        await db.games.update_one(
            {"id": game_id},
            {"$set": {"pending_capture": game_state.pending_capture}}
        )
        
        return {
            "status": "question_required",
            "question": question,
            "message": "Responda a pergunta para capturar a peça",
            "linguas_power_available": linguas_power_available
        }
    
    else:
        # Simple move
        piece.position = request.to_position
        
        # Check for special square
        square_key = f"{request.to_position[0]},{request.to_position[1]}"
        special_type = game_state.special_squares.get(square_key)
        special_effect = None
        
        if special_type == "livro":
            # LIVRO: Mandatory question - answer correctly = +1 point, wrong = lose piece
            questions = [q for q in DEFAULT_QUESTIONS if q["difficulty"] == game_state.difficulty]
            question = random.choice(questions)
            
            # Store pending special square question
            game_state.pending_capture = {
                "piece_id": piece.id,
                "type": "livro",
                "from_position": request.to_position,
                "to_position": request.to_position,
                "question": question
            }
            
            # Remove special square
            del game_state.special_squares[square_key]
            
            # Check if player has Mestre das Línguas power available
            linguas_power_available = False
            current_player_points = game_state.player1_points if game_state.current_player == 1 else game_state.player2_points
            
            for p in game_state.pieces:
                if (p.player == game_state.current_player and 
                    p.type == "mestre" and 
                    p.master_type == "linguas" and 
                    not p.used_power and
                    current_player_points >= 1):
                    linguas_power_available = True
                    break
            
            # Update game state
            await db.games.update_one(
                {"id": game_id},
                {"$set": {
                    "pieces": [p.model_dump() for p in game_state.pieces],
                    "pending_capture": game_state.pending_capture,
                    "special_squares": game_state.special_squares
                }}
            )
            
            return {
                "status": "question_required",
                "question": question,
                "message": "Casa de Livro! Acerte para ganhar 1 ponto, erre e perde a peça!",
                "special_type": "livro",
                "linguas_power_available": linguas_power_available
            }
        elif special_type == "lampada":
            # LAMPADA: Player gets to move the SAME piece again
            special_effect = {"type": "lampada", "message": "Lâmpada! Jogue novamente com esta peça!"}
            
            # Store which piece must move again
            game_state.lampada_piece_id = piece.id
            
            # Remove special square after use
            del game_state.special_squares[square_key]
            
            # DON'T switch turn - same player moves again with same piece
            # Update game state
            game_dict = game_state.model_dump()
            game_dict['created_at'] = game_dict['created_at'].isoformat()
            await db.games.update_one(
                {"id": game_id},
                {"$set": game_dict}
            )
            
            return {
                "status": "lampada_extra_move",
                "game": game_state,
                "piece_id": piece.id,
                "message": "Lâmpada! Jogue novamente com esta peça!",
                "special_effect": special_effect
            }
            
        elif special_type == "estrela":
            special_effect = {"type": "estrela", "message": "Carta de sorte! Você avançou!"}
            if game_state.current_player == 1:
                game_state.player1_points += 1
            else:
                game_state.player2_points += 1
            # Remove special square after use
            del game_state.special_squares[square_key]
        
        # Check for promotion
        if check_promotion(piece):
            # Update game state with promotion needed
            await db.games.update_one(
                {"id": game_id},
                {"$set": {"pieces": [p.model_dump() for p in game_state.pieces]}}
            )
            return {
                "status": "promotion_required",
                "piece_id": piece.id,
                "special_effect": special_effect
            }
        
        # Clear lampada piece restriction if not lampada turn
        game_state.lampada_piece_id = None
        
        # Switch turn and increment turn count
        game_state.current_player = 2 if game_state.current_player == 1 else 1
        game_state.turn_count += 1
        
        # Generate new special squares every 2 turns
        if game_state.turn_count % 2 == 0:
            new_specials = generate_special_squares(game_state.pieces)
            game_state.special_squares.update(new_specials)
        
        # Check victory
        is_over, winner = check_victory(game_state)
        if is_over:
            game_state.game_over = True
            game_state.winner = winner
        
        # Update game state
        game_dict = game_state.model_dump()
        game_dict['created_at'] = game_dict['created_at'].isoformat()
        await db.games.update_one(
            {"id": game_id},
            {"$set": game_dict}
        )
        
        return {
            "status": "success",
            "game": game_state,
            "special_effect": special_effect
        }

@api_router.post("/game/{game_id}/answer")
async def answer_question(game_id: str, request: AnswerRequest):
    """Answer a question for capture or bonus"""
    game = await db.games.find_one({"id": game_id}, {"_id": 0})
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    game_state = GameState(**game)
    
    if not game_state.pending_capture:
        raise HTTPException(status_code=400, detail="No pending question")
    
    pending = game_state.pending_capture
    question = pending["question"]
    correct = request.answer == question["correct_answer"]
    
    # Check if current player has Mestre das Línguas with power available
    linguas_master = None
    current_player_points = game_state.player1_points if game_state.current_player == 1 else game_state.player2_points
    
    for piece in game_state.pieces:
        if (piece.player == game_state.current_player and 
            piece.type == "mestre" and 
            piece.master_type == "linguas" and 
            not piece.used_power and
            current_player_points >= 1):
            linguas_master = piece
            break
    
    # Check if this is a LIVRO special square question
    is_livro = pending.get("type") == "livro"
    
    if is_livro:
        # LIVRO special square logic
        piece = next((p for p in game_state.pieces if p.id == pending["piece_id"]), None)
        
        if correct:
            # Correct answer: +1 point
            if game_state.current_player == 1:
                game_state.player1_points += 1
            else:
                game_state.player2_points += 1
            
            message = "Correto! Você ganhou 1 ponto!"
        else:
            # Wrong answer: LOSE THE PIECE
            game_state.pieces = [p for p in game_state.pieces if p.id != piece.id]
            message = "Resposta incorreta! Você perdeu a peça!"
        
        # Clear pending and lampada restriction
        game_state.pending_capture = None
        game_state.lampada_piece_id = None
        
        # Switch turn and increment turn count
        game_state.current_player = 2 if game_state.current_player == 1 else 1
        game_state.turn_count += 1
        
        # Generate new special squares every 2 turns
        if game_state.turn_count % 2 == 0:
            new_specials = generate_special_squares(game_state.pieces)
            game_state.special_squares.update(new_specials)
        
        # Check victory
        is_over, winner = check_victory(game_state)
        if is_over:
            game_state.game_over = True
            game_state.winner = winner
        
        # Update game state
        game_dict = game_state.model_dump()
        game_dict['created_at'] = game_dict['created_at'].isoformat()
        await db.games.update_one(
            {"id": game_id},
            {"$set": game_dict}
        )
        
        return {
            "status": "success",
            "correct": correct,
            "message": message,
            "game": game_state
        }
    
    # Regular capture logic
    if correct:
        # Find pieces
        piece = next((p for p in game_state.pieces if p.id == pending["piece_id"]), None)
        target_piece = next((p for p in game_state.pieces if p.id == pending["target_piece_id"]), None)
        
        # Capture successful
        piece.position = pending["to_position"]
        piece.questions_answered += 1
        
        # Check if target is mestre or aprendiz for capture count
        if target_piece.type == "mestre":
            piece.captures += 2  # Mestre counts as 2
        else:
            piece.captures += 1
        
        # Remove captured piece
        game_state.pieces = [p for p in game_state.pieces if p.id != target_piece.id]
        
        # Award points
        points = 1
        if piece.type == "mestre" and piece.master_type == "matematica":
            points = 2  # Mestre da Matemática gets +1 bonus
        
        if game_state.current_player == 1:
            game_state.player1_points += points
        else:
            game_state.player2_points += points
        
        # Check for promotion
        promotion_needed = check_promotion(piece)
        
        # Clear pending and lampada restriction
        game_state.pending_capture = None
        game_state.lampada_piece_id = None
        
        if promotion_needed:
            # Update game state
            await db.games.update_one(
                {"id": game_id},
                {"$set": {
                    "pieces": [p.model_dump() for p in game_state.pieces],
                    "pending_capture": None,
                    "lampada_piece_id": None,
                    "player1_points": game_state.player1_points,
                    "player2_points": game_state.player2_points
                }}
            )
            return {
                "status": "promotion_required",
                "correct": True,
                "piece_id": piece.id
            }
        
        # Switch turn and increment turn count
        game_state.current_player = 2 if game_state.current_player == 1 else 1
        game_state.turn_count += 1
        
        # Generate new special squares every 2 turns
        if game_state.turn_count % 2 == 0:
            new_specials = generate_special_squares(game_state.pieces)
            game_state.special_squares.update(new_specials)
        
        # Check victory
        is_over, winner = check_victory(game_state)
        if is_over:
            game_state.game_over = True
            game_state.winner = winner
        
        # Update game state
        game_dict = game_state.model_dump()
        game_dict['created_at'] = game_dict['created_at'].isoformat()
        await db.games.update_one(
            {"id": game_id},
            {"$set": game_dict}
        )
        
        return {
            "status": "success",
            "correct": True,
            "game": game_state
        }
    
    else:
        # Wrong answer - move cancelled
        game_state.pending_capture = None
        game_state.lampada_piece_id = None  # Clear lampada restriction
        
        # Still switch turn and increment turn count
        game_state.current_player = 2 if game_state.current_player == 1 else 1
        game_state.turn_count += 1
        
        # Generate new special squares every 2 turns
        if game_state.turn_count % 2 == 0:
            new_specials = generate_special_squares(game_state.pieces)
            game_state.special_squares.update(new_specials)
        
        # Update game state
        game_dict = game_state.model_dump()
        game_dict['created_at'] = game_dict['created_at'].isoformat()
        await db.games.update_one(
            {"id": game_id},
            {"$set": game_dict}
        )
        
        return {
            "status": "failed",
            "correct": False,
            "message": "Resposta incorreta! A captura falhou.",
            "game": game_state
        }

@api_router.post("/game/{game_id}/promote")
async def promote_piece(game_id: str, request: PromotionRequest):
    """Promote a piece to Mestre"""
    game = await db.games.find_one({"id": game_id}, {"_id": 0})
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    game_state = GameState(**game)
    
    # Find piece
    piece = next((p for p in game_state.pieces if p.id == request.piece_id), None)
    if not piece:
        raise HTTPException(status_code=404, detail="Piece not found")
    
    # Promote
    piece.type = "mestre"
    piece.master_type = request.master_type
    
    # Clear lampada restriction when promoting
    game_state.lampada_piece_id = None
    
    # Switch turn and increment turn count
    game_state.current_player = 2 if game_state.current_player == 1 else 1
    game_state.turn_count += 1
    
    # Generate new special squares every 2 turns
    if game_state.turn_count % 2 == 0:
        new_specials = generate_special_squares(game_state.pieces)
        game_state.special_squares.update(new_specials)
    
    # Check victory
    is_over, winner = check_victory(game_state)
    if is_over:
        game_state.game_over = True
        game_state.winner = winner
    
    # Update game state
    game_dict = game_state.model_dump()
    game_dict['created_at'] = game_dict['created_at'].isoformat()
    await db.games.update_one(
        {"id": game_id},
        {"$set": game_dict}
    )
    
    return {
        "status": "success",
        "game": game_state
    }

@api_router.post("/game/{game_id}/use-linguas-power")
async def use_linguas_power(game_id: str):
    """Use Mestre das Línguas power to auto-answer question correctly (costs 1 point)"""
    game = await db.games.find_one({"id": game_id}, {"_id": 0})
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    game_state = GameState(**game)
    
    if not game_state.pending_capture:
        raise HTTPException(status_code=400, detail="No pending question")
    
    # Find Mestre das Línguas for current player
    linguas_master = None
    for piece in game_state.pieces:
        if (piece.player == game_state.current_player and 
            piece.type == "mestre" and 
            piece.master_type == "linguas" and 
            not piece.used_power):
            linguas_master = piece
            break
    
    if not linguas_master:
        raise HTTPException(status_code=400, detail="Mestre das Línguas não disponível ou já usou o poder")
    
    # Check if player has at least 1 point
    current_points = game_state.player1_points if game_state.current_player == 1 else game_state.player2_points
    if current_points < 1:
        raise HTTPException(status_code=400, detail="Precisa de pelo menos 1 ponto para usar o poder")
    
    # Deduct 1 point
    if game_state.current_player == 1:
        game_state.player1_points -= 1
    else:
        game_state.player2_points -= 1
    
    # Mark power as used
    linguas_master.used_power = True
    
    # Process as correct answer (same logic as answering correctly)
    pending = game_state.pending_capture
    is_livro = pending.get("type") == "livro"
    
    if is_livro:
        # LIVRO: Auto-correct gives +1 point (net 0 after using power)
        if game_state.current_player == 1:
            game_state.player1_points += 1
        else:
            game_state.player2_points += 1
        
        message = "Poder usado! Resposta correta!"
        game_state.pending_capture = None
        game_state.lampada_piece_id = None  # Clear lampada restriction
        
        # Switch turn
        game_state.current_player = 2 if game_state.current_player == 1 else 1
        game_state.turn_count += 1
        
        if game_state.turn_count % 2 == 0:
            new_specials = generate_special_squares(game_state.pieces)
            game_state.special_squares.update(new_specials)
    else:
        # Regular capture
        piece = next((p for p in game_state.pieces if p.id == pending["piece_id"]), None)
        target_piece = next((p for p in game_state.pieces if p.id == pending["target_piece_id"]), None)
        
        piece.position = pending["to_position"]
        piece.questions_answered += 1
        
        if target_piece.type == "mestre":
            piece.captures += 2
        else:
            piece.captures += 1
        
        game_state.pieces = [p for p in game_state.pieces if p.id != target_piece.id]
        
        # Award capture point (but power cost 1, so net +0 for non-matematica)
        points = 1
        if piece.type == "mestre" and piece.master_type == "matematica":
            points = 2
        
        if game_state.current_player == 1:
            game_state.player1_points += points
        else:
            game_state.player2_points += points
        
        message = "Poder usado! Captura bem-sucedida!"
        game_state.pending_capture = None
        game_state.lampada_piece_id = None  # Clear lampada restriction
        
        # Check promotion
        if check_promotion(piece):
            await db.games.update_one(
                {"id": game_id},
                {"$set": {
                    "pieces": [p.model_dump() for p in game_state.pieces],
                    "pending_capture": None,
                    "lampada_piece_id": None,
                    "player1_points": game_state.player1_points,
                    "player2_points": game_state.player2_points
                }}
            )
            return {
                "status": "promotion_required",
                "piece_id": piece.id,
                "message": message
            }
        
        # Switch turn
        game_state.current_player = 2 if game_state.current_player == 1 else 1
        game_state.turn_count += 1
        
        if game_state.turn_count % 2 == 0:
            new_specials = generate_special_squares(game_state.pieces)
            game_state.special_squares.update(new_specials)
    
    # Check victory
    is_over, winner = check_victory(game_state)
    if is_over:
        game_state.game_over = True
        game_state.winner = winner
    
    # Update game state
    game_dict = game_state.model_dump()
    game_dict['created_at'] = game_dict['created_at'].isoformat()
    await db.games.update_one(
        {"id": game_id},
        {"$set": game_dict}
    )
    
    return {
        "status": "success",
        "message": message,
        "game": game_state
    }

@api_router.get("/questions")
async def get_all_questions():
    """Get all questions from database and defaults"""
    db_questions = await db.questions.find({}, {"_id": 0}).to_list(1000)
    return {"questions": DEFAULT_QUESTIONS + db_questions}

@api_router.post("/questions", response_model=Question)
async def add_question(request: QuestionCreate):
    """Add a custom question"""
    question = Question(**request.model_dump())
    
    question_dict = question.model_dump()
    await db.questions.insert_one(question_dict)
    
    return question

@api_router.get("/")
async def root():
    return {"message": "Guardiões do Conhecimento API"}


# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
