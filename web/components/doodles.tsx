function Computer() {
  return (
    <svg className="computer" viewBox="0 0 210 208">
      {/* The cable has a mind of its own. */}
      <path d="M152 99C218 91 201 57 185 68C170 81 208 103 204 136Q201 151 188 145" />
      <path fill="var(--lime)" d="M188 136Q196 144 183 153L169 143L179 132Z" />
      <path d="M175 137L167 131M182 132L175 126" />
      <path d="M32 39L15 22M50 29L45 7M21 56L5 52" strokeWidth="4.5"/>
      <path fill="var(--pink)" d="M153 11L179 3L169 21L185 19L150 49L157 32L140 36Z" />
      <path fill="var(--lime)" d="M68 134Q45 148 44 171L61 163Q40 186 44 202Q85 186 91 164L94 177Q110 157 102 134Z"/>
      <path fill="var(--pink)" d="M83 135Q83 166 59 184L69 159L61 161L73 137Z" />
      <path d="M34 160L25 175M105 179L96 194" />
      <path fill="var(--accent)" d="M45 45Q59 27 74 26L146 39Q161 41 160 59L155 120Q155 133 132 144Z" />
      <path fill="currentColor" d="M130 142L145 134L138 150L117 156L45 147L42 130Z"/>
      <path fill="var(--lilac)" d="M33 54Q34 37 48 39L124 48Q142 49 138 68L132 134Q131 148 117 145L40 136Q24 135 26 123Z" />
      <path fill="currentColor" d="M43 65Q44 51 59 55L114 61Q127 62 124 77L121 106Q120 114 107 114L51 107Q36 106 39 95Z" />
      <path d="M43 120L46 120M94 128L117 130" strokeWidth="5"/>
      <path d="M146 81L145 104M152 76L151 98M138 53L149 46" strokeWidth="2.4"/>
      <g stroke="var(--paper)" strokeWidth="3.3">
        <path d="M62 83Q49 73 60 66Q73 60 75 72Q77 83 66 81Q57 77 65 71L68 73" />
        <path d="M94 72L109 88M93 87L110 73" strokeWidth="4.7"/>
        <path d="M66 90Q79 103 97 93"/>
      </g>
      <path fill="var(--pink)" d="M78 98Q84 100 95 96Q99 120 86 119Q75 118 78 98Z"/>
      <path d="M86 99L87 107" strokeWidth="2.4"/>
      <path d="M129 170Q144 174 150 162M138 183L144 181"/>
    </svg>
  );
}

function Saucer() {
  return (
    <svg className="saucer" viewBox="0 0 204 205">
      <path strokeWidth="2.8" strokeDasharray="6 9" d="M5 143C77 168 76 67 38 89C18 104 77 133 74 62"/>
      <g transform="rotate(14 118 69)">
        <path fill="var(--lilac)" strokeDasharray="5 8" strokeWidth="2" d="M98 92L65 190Q122 204 175 184L141 92Z"/>
        <path fill="currentColor" d="M56 84C67 118 168 117 183 84Z"/>
        <path fill="var(--accent)" d="M42 76C45 44 188 44 197 74C206 103 43 111 42 76Z"/>
        <path fill="white" d="M73 69C74 -5 165 1 168 67Q128 89 73 69Z"/>
        <path d="M85 50Q87 38 98 31" strokeWidth="5" stroke="var(--lilac)"/>
        <path d="M122 45L130 27"/>
        <circle cx="131" cy="25" r="5" fill="var(--pink)"/>
        <path fill="var(--lime)" d="M91 75Q92 37 121 39Q151 41 151 74Q123 81 91 75Z"/>
        <path d="M101 53q10 0 13 12q-12 1-13-12Zm38-1q-9 1-13 13q11 0 13-13Z" fill="#1f1b46" stroke="#1f1b46"/>
        <path stroke="#1f1b46" d="M117 69q3 4 6-1" strokeWidth="2"/>
        <g fill="var(--pink)" strokeWidth="2.5">
          <ellipse cx="61" cy="78" rx="7" ry="5"/>
          <ellipse cx="90" cy="86" rx="7" ry="5"/>
          <ellipse cx="121" cy="89" rx="7" ry="5"/>
          <ellipse cx="153" cy="85" rx="7" ry="5"/>
          <ellipse cx="181" cy="77" rx="7" ry="5"/>
        </g>
        <path d="M105 116L100 127M142 114L150 134M96 169L93 179" />
        <g transform="rotate(-29 121 151)">
          <path fill="var(--pink)" d="M119 140Q116 123 101 128Q90 133 93 146Q96 158 118 172Q149 153 146 139Q141 114 119 140Z"/>
          <path d="M101 141Q101 136 106 136" stroke="white"/>
        </g>
      </g>
      <path d="M29 23Q30 41 46 44Q31 46 28 62Q26 48 11 44Q27 41 29 23Z" fill="var(--lime)"/>
    </svg>
  );
}

function Planet() {
  return (
    <svg className="planet" viewBox="0 0 190 160">
      <path fill="var(--lime)" d="M161 85C136 136 62 147 14 122C-7 112 14 78 81 55Q111 48 130 46Z"/>
      <path fill="var(--pink)" d="M40 85C34 38 72 12 110 20C155 28 172 83 145 116C122 147 52 147 40 85Z"/>
      <path d="M59 52Q67 37 82 35M90 32L93 32" stroke="white" strokeWidth="6"/>
      <ellipse cx="83" cy="66" rx="5.5" ry="11" fill="#1f1b46" stroke="#1f1b46" transform="rotate(-13 83 66)"/>
      <path stroke="#1f1b46" d="M103 63L114 55M103 63L117 64M86 83Q100 90 108 76" strokeWidth="5"/>
      <path fill="var(--lime)" d="M39 79C-12 123 54 115 109 95Q196 61 141 45L135 38C243 27 151 113 68 126Q15 135 6 116Q-3 97 40 69Z"/>
      <path d="M151 87L160 81M175 49Q193 67 121 102" strokeWidth="2"/>
      <path d="M21 9Q23 25 38 28Q23 30 20 47Q18 31 4 28Q18 25 21 9Z" fill="var(--accent)"/>
      <path d="M166 115L166 137M156 126L177 125M47 142L43 153M37 146L53 150"/>
      <circle cx="139" cy="17" r="5" fill="var(--lime)"/>
    </svg>
  );
}

export function Doodles() {
  return (
    <div className="doodles" aria-hidden="true">
      <Computer />
      <Saucer />
      <Planet />
      <svg className="code" viewBox="0 0 118 74" strokeWidth="6">
        <path d="M34 16Q22 23 6 36L31 56M75 5Q59 35 45 69M91 19L111 41L85 56"/>
      </svg>
      <svg className="spark" viewBox="0 0 70 66">
        <path fill="var(--accent)" d="M23 15Q23 36 44 40Q25 41 23 62Q20 41 3 39Q21 35 23 15Z"/>
        <path d="M53 3Q54 16 66 19Q54 21 52 33Q51 21 40 18Q52 15 53 3Z"/>
      </svg>
      <svg className="twinkle" viewBox="0 0 44 49">
        <path fill="var(--accent)" d="M23 3Q25 22 41 25Q25 27 21 46Q19 28 3 24Q20 20 23 3Z"/>
      </svg>
    </div>
  );
}
