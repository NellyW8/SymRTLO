from ..baseTemplate import BaseTemplate, Namespace, AnalysisResults, VarInfo
from .flattening import FlatteningOptimizer
from .commonSub import CommonSubexpressionTemplate
from .expressionPattern import ExpressionOptimizer
from .criticalPath import CriticalPathTemplate
from .DeadCode import DeadVariableEliminator
from .multiplyConstant import MultiplyByConstantTemplate
from .loopFusion import LoopFusionTemplate
from .constantFolding import ConstantFolding
from .FSM import FSMMinimizationTemplate
