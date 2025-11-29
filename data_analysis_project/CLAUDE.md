# CLAUDE.md - Guidelines for Data Analysis Project

## Commands
- Install: `pip install -r requirements.txt`
- Run tests: `pytest tests/`
- Run single test: `pytest tests/test_data_processor.py::test_clean_data`
- Format code: `black src/ tests/`
- Lint code: `pylint src/ tests/`
- Run notebook: `jupyter lab notebooks/exploratory_analysis.ipynb`

## Code Style Guidelines
- **Imports**: Group imports by standard library, third-party, and local modules
- **Typing**: Use type hints for all function parameters and return values
- **Docstrings**: Google-style docstrings with Args, Returns, Raises sections
- **Naming**: snake_case for variables/functions, PascalCase for classes
- **Error Handling**: Use specific exceptions with informative messages
- **Testing**: Test all public functions, use fixtures for test data
- **DataFrame modifications**: Create copies to avoid modifying originals
- **Plotting**: Use consistent styling via the visualization module

## Project Structure
- `data/`: Raw and processed data files
- `notebooks/`: Jupyter notebooks for exploration and analysis
- `src/`: Python modules with core functionality
- `tests/`: Unit tests organized by module
- `docs/`: Documentation files