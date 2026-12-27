
from orchestration.graph import run_orbit

print("\nORBIT AI COPILOT")
print("=" * 40)

query = input("Enter your request: ")

result = run_orbit(query)

print("\nORBIT RESPONSE:")
print(result["response"])

print("\nAGENT EXECUTION TRACE:")
for step in result["agent_trace"]:
    print("->", step)

print("\nTOOL RESULTS:")
for item in result["execution_results"]:
    print(item)
