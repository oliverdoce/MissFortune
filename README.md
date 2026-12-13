# MissFortune Trading Bot

A sophisticated cryptocurrency trading bot with machine learning-based signal generation, automated order execution, and real-time monitoring dashboard.

## ⚠️ Important Security Notice

**NEVER commit real API keys to version control!**

This project requires Binance API credentials. Always:
- Use `.env` files for credentials (already in `.gitignore`)
- Copy `.env.example` to `.env` and fill in your keys
- Test on TESTNET before using MAINNET
- Never enable withdrawal permissions on API keys
- Use IP whitelist restrictions
- Enable 2FA on your Binance account

## 🏗️ Architecture

The system consists of three main components:

### 1. Python Signals (`python_signals/`)
Machine learning-based signal generation and backtesting
- Multi-timeframe technical analysis (1h, 4h, 1d, 1w, 1M)
- ML model training with walk-forward validation
- Real-time data collection via WebSocket
- Backtesting and performance diagnostics
- FastAPI server for signal delivery

### 2. Java Execution (`java_execution/`)
Order execution and Binance API integration
- Listens for signals from Python server
- Executes trades on Binance
- Order management and position tracking
- Risk management

### 3. JavaScript Dashboard (`js_dashboard/`)
Real-time monitoring and visualization
- Live trading dashboard
- Performance metrics
- Signal visualization
- Built with Vite + React

## 🚀 Quick Start

### Prerequisites

- Python 3.8+
- Java 11+
- Node.js 16+
- Maven
- Binance account (testnet or mainnet)

### 1. Setup Environment Variables

```bash
# Copy the example file
cp shared/.env.example shared/.env

# Edit shared/.env and add your Binance API credentials
# For testing, use TESTNET keys from: https://testnet.binance.vision/
```

### 2. Python Signals Setup

```bash
cd python_signals

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Initialize database
python init_db.py

# Backfill historical data
python backfill_features.py

# Train ML model
python train_model.py

# Run backtests
python backtest.py

# Start signal server
uvicorn server:app --reload --port 8001
```

### 3. Java Execution Setup

```bash
cd java_execution

# Set environment variables (or use shared/.env)
# Windows:
set BINANCE_API_KEY=your_api_key_here
set BINANCE_API_SECRET=your_api_secret_here

# Linux/Mac:
export BINANCE_API_KEY="your_api_key_here"
export BINANCE_API_SECRET="your_api_secret_here"

# Build and run
mvn clean install
mvn exec:java -Dexec.mainClass="com.example.tradingbot.SignalListener"
```

### 4. Dashboard Setup

```bash
cd js_dashboard

# Install dependencies
npm install

# Start development server
npm run dev
```

## 📊 Components Details

### Python Signals

**Key Files:**
- `config.py` - Configuration for timeframes and parameters
- `binance_client.py` - Binance API client wrapper
- `features.py` - Technical indicator calculations
- `train_model.py` - ML model training
- `backtest.py` - Backtesting engine
- `server.py` - FastAPI signal server
- `data_collector.py` - Historical data collection
- `websocket_collector.py` - Real-time data streaming

**Available Scripts:**
- `init_db.py` - Initialize SQLite database
- `backfill_features.py` - Backfill historical features
- `train_model.py` - Train basic model
- `train_model_gridSL.py` - Train with grid search and stop-loss
- `train_model_timesplit.py` - Train with time-based validation
- `walk_forward_eval.py` - Walk-forward validation
- `diagnostics.py` - Model performance diagnostics

### Java Execution

**Key Components:**
- `Config.java` - Configuration and environment variables
- `OrderExecutor.java` - Binance order execution
- `SignalListener.java` - Listen for Python signals

### JavaScript Dashboard

Built with modern web technologies:
- Vite for fast development
- React for UI components
- Real-time updates via WebSocket/API

## 🧪 Testing

### Using Binance TESTNET

1. **Spot Testnet**: https://testnet.binance.vision/
2. **Futures Testnet**: https://testnet.binancefuture.com/

Get testnet API keys and use them in your `.env` file for safe testing.

### Backtesting

```bash
cd python_signals

# Run standard backtest
python backtest.py

# Run fixed backtest
python backtestFixed.py

# Walk-forward evaluation
python walk_forward_eval.py --months-oos 12 --plot
```

## 📈 Trading Strategy

The bot uses:
- Multi-timeframe analysis (1h to 1M)
- Technical indicators: RSI, EMA, Volume MA
- Machine learning for signal generation
- Risk management with stop-loss
- Position sizing based on confidence

## ⚙️ Configuration

Edit `python_signals/config.py` to customize:
- Trading symbol (default: BTCUSDT)
- Timeframes to analyze
- Technical indicator parameters
- Prediction thresholds
- Risk management settings

## 📝 Command Reference

See `Commandos.example.txt` for detailed command reference.

## 🔒 Security Best Practices

1. **API Keys**
   - Never commit real keys to git
   - Use environment variables or `.env` files
   - Restrict API key permissions
   - Use IP whitelist
   - Rotate keys regularly

2. **Testing**
   - Always test on TESTNET first
   - Verify all logic before MAINNET
   - Start with small position sizes

3. **Monitoring**
   - Monitor bot activity regularly
   - Set up alerts for unusual behavior
   - Keep logs of all trades

4. **Risk Management**
   - Never risk more than you can afford to lose
   - Use stop-loss orders
   - Diversify positions
   - Don't over-leverage

## 📚 Documentation

- **Binance API**: https://binance-docs.github.io/apidocs/
- **Python Binance**: https://python-binance.readthedocs.io/
- **FastAPI**: https://fastapi.tiangolo.com/

## ⚠️ Disclaimer

This trading bot is for educational purposes. Cryptocurrency trading involves substantial risk of loss. The authors are not responsible for any financial losses incurred through the use of this software. Always:

- Understand the risks involved
- Test thoroughly on testnet
- Start with small amounts
- Never invest more than you can afford to lose
- Comply with local regulations

## 🤝 Contributing

Contributions are welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## 📄 License

[Add your license here]

## 🆘 Support

For issues and questions:
- Check existing documentation
- Review Binance API docs
- Test on testnet first
- Check logs for error messages

---

**Remember: Trading cryptocurrencies carries risk. This bot is a tool, not a guarantee of profit. Always trade responsibly.**
