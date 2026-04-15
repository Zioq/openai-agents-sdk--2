import streamlit as st
import asyncio
from agents import Agent, Runner, SQLiteSession, WebSearchTool,FileSearchTool

import os
import dotenv
dotenv.load_dotenv()
from openai import OpenAI
client = OpenAI()

VECTOR_STORE_ID = os.getenv("VECTOR_STORE_ID")

# Initialize agent & session in the session_state
if "agent" not in st.session_state:
    st.session_state["agent"] = Agent(
        name = "Life Coach Agent",
        instructions= """ 
			You are a personal life coach AI Agent to help user making thier life much better.
            You have access to the following tools:
			- Web Search Tool: Use this tool to give user best tips for adivce for their life issue. Using this tool is high priority to give an answer for user ONLY LIFE COACH TIPs
               - File Search Tool: Use this tool when the user asks a question about facts related to themselves. Or when they ask questions about specific files.
		""",
        tools = [
             WebSearchTool(),
             FileSearchTool(
                  vector_store_ids = [VECTOR_STORE_ID],
                    max_num_results = 3
             )
        ]
	)
agent = st.session_state["agent"]

if "session" not in st.session_state:
    st.session_state["session"] = SQLiteSession("chat-history", "life-coach-agent-memory.db")
session = st.session_state["session"]


# Initialize prompt
prompt = st.chat_input(
    "Write a message for your assistnat",
    accept_file=True, # Use OpenAI Vector stores to analyze uploaded files
)

# update_statue container function
def update_status(status_container, event):
     status_message = {
        'response.web_search_call.completed':("✅ Web Search completed", "complete"),
        'response.web_search_call.in_progress': ("🌐 Start web searching... ", "running"),
        'response.web_search_call.searching': ("🔍 Web Search In progress...", "running"),

        'response.file_search_call.completed':("✅ File Search completed", "complete"),
        'response.file_search_call.in_progress': ("💾 Start file searching... ", "running"),
        'response.file_search_call.searching': ("💾 File Search In progress...", "running"),

        'response.completed': (" ", "complete"),
     }

     if event in status_message:
          label, state = status_message[event]
          status_container.update(label = label, state = state)    

# run_agent funciton
async def run_agent(message):
     with st.chat_message("ai"):
          #Create a container for AI response
          status_container = st.status("⏳", expanded=False)
          text_placeholder = st.empty()
          response = ""
          stream = Runner.run_streamed(
               agent,
               message,
               session=session
          )

          async for event in stream.stream_events():
               if event.type == "raw_response_event":
                    update_status(status_container, event.data.type)
                    if event.data.type == "response.output_text.delta":
                         response += event.data.delta
                         text_placeholder.write(response)

# Show AI / Human Q&A with avatar
async def paint_history():
     messages = await session.get_items()
     for message in messages:
          if "role" in message:
               with st.chat_message(message["role"]):
                    if message["role"] == "user":
                        content = message["content"]
                        if isinstance(content, str):
                            st.write(content)

                    else:
                         if message["type"] == "message":
                              st.write(message["content"][0]["text"])
          if "type" in message:
               message_type = message["type"]
               if message_type == "web_search_call":
                    with st.chat_message("ai"):
                         st.write("Searched the web...")
               if message_type == "file_search_call":
                    with st.chat_message("ai"):
                         st.write("🗂️ Searched your file(s)...")

#Print all converstaions whenever UI rerendered.
asyncio.run(paint_history()) 

# Text based prompt execution
if prompt:
    for file in prompt.files:
        if file.type.startswith("text/"):
            with st.chat_message("ai"):
                with st.status("⏳ Uploading file...") as status:
                    # Upload file to OpenAI, and it returns file object
                    uploaded_file = client.files.create(
                        file = (file.name, file.getvalue()),
                        purpose="user_data",
                    )
                    status.update(label = "📤 Attaching file...")
                    # Attach the file to vector store
                    client.vector_stores.files.create(
                        vector_store_id=VECTOR_STORE_ID,
                        file_id = uploaded_file.id
                    )

                    status.update(label="🎉 File uploaded", state="complete")

    if prompt.text:
        with st.chat_message("human"):
            st.write(prompt.text)
        asyncio.run(run_agent(prompt.text)) # Be aware of this: chat_meesage("ai") cannot be executed in the chat_message("human")


with st.sidebar:
    reset = st.button("Reset memory")
    if reset:
        asyncio.run(session.clear_session())
         

          

          