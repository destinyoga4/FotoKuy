import customtkinter as ctk


class HomePage(ctk.CTkFrame):

    def __init__(self, parent, on_solo=None, on_together=None):

        super().__init__(parent)

        self.on_solo = on_solo
        self.on_together = on_together

        self.build_ui()

    def build_ui(self):


        title = ctk.CTkLabel(
            self,
            text="WELCOME TO FOTOSKUY",
            font=("Arial", 36, "bold")
        )

        title.pack(pady=(50, 20))

        desc = ctk.CTkLabel(
            self,
            text="Software Photobooth terseru sedunia.",
            font=("Arial", 16)
        )

        desc.pack()

        question = ctk.CTkLabel(
            self,
            text="Apakah anda ingin foto sendiri atau bersama teman?",
            font=("Arial", 18)
        )

        question.pack(pady=(50, 30))

        button_frame = ctk.CTkFrame(
            self,
            fg_color="transparent"
        )

        button_frame.pack()

        solo_btn = ctk.CTkButton(
            button_frame,
            text="SOLO",
            width=250,
            height=180,
            font=("Arial", 28, "bold"),
            command=self.handle_solo
        )

        solo_btn.pack(
            side="left",
            padx=20
        )

        mabar_btn = ctk.CTkButton(
            button_frame,
            text="PLAY TOGETHER\n\nFoto Bareng Online",
            width=250,
            height=180,
            font=("Arial", 22, "bold"),
            fg_color="#f0627b",
            hover_color="#ff7f96",
            command=self.handle_together
        )

        mabar_btn.pack(
            side="left",
            padx=20
        )

    def handle_solo(self):

        if self.on_solo:
            self.on_solo()

    def handle_together(self):

        if self.on_together:
            self.on_together()